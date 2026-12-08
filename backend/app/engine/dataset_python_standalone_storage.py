"""Standalone Python Dataset DDL, contracts, and snapshot restore helpers."""

STANDALONE_STORAGE = r'''
DATASET_METADATA = sa.MetaData()
DATASET_DEFINITIONS = sa.Table("superstep_dataset_definitions", DATASET_METADATA,
    sa.Column("dataset_id", sa.String(100), primary_key=True),
    sa.Column("contract", sa.JSON, nullable=False),
    sa.Column("auto_number_counter", sa.BigInteger, nullable=False, server_default="0"),
)
DATASET_ROWS = sa.Table("superstep_dataset_rows", DATASET_METADATA,
    sa.Column("dataset_id", sa.String(100), sa.ForeignKey(DATASET_DEFINITIONS.c.dataset_id), primary_key=True),
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("values", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    sa.Column("formula_errors", sa.JSON(none_as_null=True)),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.Column("created", sa.Float, nullable=False),
    sa.Column("updated", sa.Float, nullable=False),
)
sa.Index("ix_superstep_dataset_rows_order", DATASET_ROWS.c.dataset_id, DATASET_ROWS.c.created, DATASET_ROWS.c.id)
DATASET_KEYS = sa.Table("superstep_dataset_keys", DATASET_METADATA,
    sa.Column("dataset_id", sa.String(100), primary_key=True),
    sa.Column("field", sa.String(63), primary_key=True),
    sa.Column("digest", sa.String(64), primary_key=True),
    sa.Column("row_id", sa.String(32), nullable=False),
    sa.ForeignKeyConstraint(["dataset_id", "row_id"], [DATASET_ROWS.c.dataset_id, DATASET_ROWS.c.id]),
)
sa.Index("ix_superstep_dataset_keys_row", DATASET_KEYS.c.dataset_id, DATASET_KEYS.c.row_id)
DATASET_RECEIPTS = sa.Table("superstep_dataset_receipts", DATASET_METADATA,
    sa.Column("dataset_id", sa.String(100), sa.ForeignKey(DATASET_DEFINITIONS.c.dataset_id), primary_key=True),
    sa.Column("operation_id", sa.String(128), primary_key=True),
    sa.Column("fingerprint", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON, nullable=False),
    sa.Column("created", sa.Float, nullable=False),
)

DATASET_EDGES = sa.Table("superstep_dataset_edges", DATASET_METADATA,
    sa.Column("dataset_id", sa.String(100), primary_key=True),
    sa.Column("row_id", sa.String(32), primary_key=True),
    sa.Column("field", sa.String(63), primary_key=True),
    sa.Column("target_dataset_id", sa.String(100), nullable=False),
    sa.Column("target_row_id", sa.String(32), nullable=False),
    sa.CheckConstraint("dataset_id <> target_dataset_id"),
    sa.ForeignKeyConstraint(["dataset_id", "row_id"], [DATASET_ROWS.c.dataset_id, DATASET_ROWS.c.id]),
    sa.ForeignKeyConstraint(["target_dataset_id", "target_row_id"], [DATASET_ROWS.c.dataset_id, DATASET_ROWS.c.id]),
)
sa.Index("ix_superstep_dataset_edges_target", DATASET_EDGES.c.target_dataset_id, DATASET_EDGES.c.target_row_id)


def dataset_backend(binding: str) -> str:
    setting = f"{binding}_BACKEND"
    backend = os.getenv(setting)
    if not backend:
        raise AppError("DATASET_BINDING_MISSING", setting=setting, choices="superstep, sqlite, postgresql")
    if backend not in {"superstep", "sqlite", "postgresql"}:
        raise AppError("DATASET_BINDING_INVALID", setting=setting, choices="superstep, sqlite, postgresql")
    return backend


def dataset_database(binding: str, backend: str, *, setup: bool = False):
    dataset_id = os.getenv(f"{binding}_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", dataset_id):
        raise AppError("DATASET_BINDING_INVALID", setting=f"{binding}_ID")
    if backend == "sqlite":
        path = os.getenv(f"{binding}_SQLITE_PATH")
        if not path or path == ":memory:":
            raise AppError("DATASET_BINDING_MISSING", setting=f"{binding}_SQLITE_PATH")
        location = Path(path).expanduser().resolve()
        if not setup and not location.is_file():
            raise AppError("DATASET_SETUP_REQUIRED", binding=binding)
        url = sa.URL.create("sqlite+pysqlite", database=location.as_uri(),
                            query={"uri": "true", "mode": "rwc" if setup else "rw", "timeout": "10"})
    else:
        dsn = os.getenv(f"{binding}_POSTGRES_DSN")
        if not dsn:
            raise AppError("DATASET_BINDING_MISSING", setting=f"{binding}_POSTGRES_DSN")
        try:
            url = sa.make_url(dsn)
        except (ValueError, sa.exc.ArgumentError):
            raise AppError("DATASET_BINDING_INVALID", setting=f"{binding}_POSTGRES_DSN") from None
        if url.drivername not in {"postgresql", "postgresql+psycopg"} or not url.database:
            raise AppError("DATASET_BINDING_INVALID", setting=f"{binding}_POSTGRES_DSN")
        url = url.set(drivername="postgresql+psycopg")
    try:
        options = {"connect_args": {"connect_timeout": 10}} if backend == "postgresql" else {}
        engine = sa.create_engine(url, poolclass=sa.pool.NullPool, hide_parameters=True, **options)
    except (ImportError, ValueError, sa.exc.SQLAlchemyError):
        raise AppError("DATASET_STORAGE_ERROR", binding=binding) from None
    if backend == "sqlite":
        @sa.event.listens_for(engine, "connect")
        def register_fold(dbapi_connection, _record):
            dbapi_connection.create_function(TEXT_FOLD_FUNCTION, 1, fold_text, deterministic=True)
            dbapi_connection.execute("PRAGMA foreign_keys = ON")
    return engine, dataset_id


def dataset_contract(binding: str) -> dict:
    columns = DATASET_BINDINGS[binding]["columns"]
    return {"version": 1, "columns": {column["key"]: {**column, "options": sorted(column["options"])} for column in columns}}


def dataset_relation_targets(binding: str) -> set[str]:
    return {column["relation"]["target_binding"] for column in DATASET_BINDINGS[binding]["columns"]
            if column["kind"] == "relation"}


def dataset_dependency_closure(binding: str) -> list[str]:
    pending = [binding]
    for source in pending:
        for target in sorted(dataset_relation_targets(source)):
            if target not in pending:
                pending.append(target)
    return pending


@contextmanager
def dataset_storage_groups(bindings, *, setup: bool):
    with ExitStack() as resources:
        backends = {binding: dataset_backend(binding) for binding in bindings}
        groups, locations = {}, {}
        for binding, backend in backends.items():
            for target in dataset_relation_targets(binding):
                if backends.get(target) != backend:
                    raise AppError("DATASET_BINDING_INVALID", setting=target)
            if backend == "superstep":
                if dataset_relation_targets(binding):
                    dataset_connected_contract(binding)
                continue
            engine, dataset_id = dataset_database(binding, backend, setup=setup)
            resources.callback(engine.dispose)
            locations[binding] = (engine.url, dataset_id)
            group = groups.setdefault(engine.url, (engine, {}))[1]
            group[binding] = dataset_id

        for binding, (location, dataset_id) in locations.items():
            for target in dataset_relation_targets(binding):
                target_location, target_id = locations[target]
                if target_location != location or target_id == dataset_id:
                    raise AppError("DATASET_BINDING_INVALID", setting=target)
        yield groups.values()


def dataset_local_contract(binding: str, ids: dict[str, str]) -> dict:
    contract = dataset_contract(binding)
    for column in contract["columns"].values():
        if relation := column.get("relation"):
            target = relation["target_binding"]
            display = dataset_contract(target)["columns"].get(relation["display_key"])
            if display is None or display["kind"] not in TEXT_KINDS:
                raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", binding=target)
            column["relation"] = {"target_dataset_id": ids[target], "display_key": relation["display_key"]}
    return contract


def dataset_check_schema(connection, dataset_id: str, binding: str, contract: dict) -> None:
    stored = connection.scalar(sa.select(DATASET_DEFINITIONS.c.contract).where(DATASET_DEFINITIONS.c.dataset_id == dataset_id))
    if stored is None:
        raise AppError("DATASET_SETUP_REQUIRED", binding=binding)
    if stored != contract:
        raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", binding=binding)


def dataset_check_storage(connection, binding: str, *, relations: bool = False) -> None:
    inspector = sa.inspect(connection)
    if (not all(inspector.has_table(table.name) for table in DATASET_METADATA.sorted_tables
                if table is not DATASET_EDGES or relations)
            or not any(column["name"] == "created" for column in inspector.get_columns(DATASET_RECEIPTS.name))
            or not any(column["name"] == "formula_errors" for column in inspector.get_columns(DATASET_ROWS.name))):
        raise AppError("DATASET_SETUP_REQUIRED", binding=binding)


def dataset_formulas(columns: dict[str, dict]) -> dict[str, Formula]:
    expressions = {}
    for field, column in columns.items():
        formula = column.get("formula")
        if formula is not None:
            if formula.get("version") != 1:
                raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", field=field)
            expressions[field] = formula["expression"]
    try:
        return compile_formulas({field: column["kind"] for field, column in columns.items()}, expressions)
    except FormulaDefinitionError as exc:
        raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", field=exc.column or "") from exc


def dataset_read_only(column: dict) -> bool:
    return column.get("formula") is not None or column["kind"] in READ_ONLY_KINDS


def dataset_restore_snapshot(connection, dataset_id: str, binding: str, columns: dict, formulas: dict[str, Formula]) -> list:
    path = Path(__file__).with_name("dataset-snapshots.json")
    if not path.is_file():
        return []
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise AppError("DATASET_SNAPSHOT_INVALID", binding=binding) from None
    snapshots = document.get("snapshots") if isinstance(document, dict) else None
    if not isinstance(snapshots, list):
        raise AppError("DATASET_SNAPSHOT_INVALID", binding=binding)
    chosen = next((item for item in snapshots if isinstance(item, dict) and item.get("binding") == binding), None)
    if chosen is None:
        return []
    contract = dataset_contract(binding)
    rows = chosen.get("rows")
    if chosen.get("contract") != contract:
        raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", binding=binding)
    if not isinstance(rows, list):
        raise AppError("DATASET_SNAPSHOT_INVALID", binding=binding)
    if len(rows) > SNAPSHOT_MAX_ROWS:
        raise AppError("DATASET_SNAPSHOT_TOO_LARGE", max=SNAPSHOT_MAX_ROWS)
    prepared = []
    for item in rows:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not re.fullmatch(r"[a-f0-9]{32}", item["id"]):
            raise AppError("DATASET_SNAPSHOT_INVALID", binding=binding)
        values = item.get("values")
        if not isinstance(values, dict) or set(values) - set(columns):
            raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", binding=binding)
        try:
            stored = {field: dataset_normalize(column, values.get(field, column["default"]))
                      for field, column in columns.items()
                      if field not in formulas and column["kind"] not in SYSTEM_TIME_KINDS | {"relation"}}
            links = {field: dataset_normalize(column, values[field]) for field, column in columns.items()
                     if column["kind"] == "relation" and values.get(field) is not None}
        except AppError:
            raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", binding=binding) from None
        stored, errors = materialize_formulas(formulas, stored)
        if dataset_size(stored) > MAX_ROW_BYTES:
            raise AppError("DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES)
        now = dataset_now()
        created, updated = item.get("created", now), item.get("updated", now)
        if type(created) not in (int, float) or type(updated) not in (int, float):
            raise AppError("DATASET_SNAPSHOT_INVALID", binding=binding)
        prepared.append((item["id"], stored, errors, created, updated, links))
    watermark = max((stored.get(field) or 0 for _, stored, _, _, _, _ in prepared
                     for field, column in columns.items() if column["kind"] == "auto_number"), default=0)
    definitions = DATASET_DEFINITIONS
    connection.execute(definitions.update().where(definitions.c.dataset_id == dataset_id,
                                                   definitions.c.auto_number_counter < watermark)
                       .values(auto_number_counter=watermark))
    restored = []
    for row_id, stored, errors, created, updated, links in prepared:
        if connection.scalar(sa.select(DATASET_ROWS.c.id).where(DATASET_ROWS.c.dataset_id == dataset_id, DATASET_ROWS.c.id == row_id)) is not None:
            continue
        count = connection.scalar(sa.select(sa.func.count()).select_from(DATASET_ROWS).where(DATASET_ROWS.c.dataset_id == dataset_id))
        if count >= MAX_DATASET_ROWS:
            raise AppError("DATASET_ROW_LIMIT", max=MAX_DATASET_ROWS)
        connection.execute(DATASET_ROWS.insert().values(dataset_id=dataset_id, id=row_id, values=stored,
                                                        formula_errors=errors, revision=1, created=created, updated=updated))
        entries = [{"dataset_id": dataset_id, "field": field, "digest": key_digest(stored[field]), "row_id": row_id}
                   for field, column in columns.items() if column["unique"] and stored.get(field) is not None]
        if entries:
            try:
                connection.execute(DATASET_KEYS.insert(), entries)
            except sa.exc.IntegrityError:
                raise AppError("DATASET_UNIQUE_CONFLICT") from None

        restored.extend((dataset_id, row_id, field, columns[field]["relation"]["target_dataset_id"], target)
                        for field, target in links.items())
    return restored


def dataset_lock(connection, dataset_ids) -> None:
    for dataset_id in sorted(set(dataset_ids)):
        connection.execute(DATASET_DEFINITIONS.update().where(DATASET_DEFINITIONS.c.dataset_id == dataset_id)
                           .values(dataset_id=DATASET_DEFINITIONS.c.dataset_id))


def setup_datasets(*, create: bool) -> None:
    with dataset_storage_groups(DATASET_BINDINGS, setup=create) as groups:
        for engine, ids in groups:
            binding = next(iter(ids))
            postgres = engine.dialect.name == "postgresql"
            contracts = {name: dataset_local_contract(name, ids) for name in ids}
            try:
                with engine.begin() as connection:
                    if create:
                        if not postgres:
                            connection.exec_driver_sql("BEGIN IMMEDIATE")
                        DATASET_METADATA.create_all(connection)
                        if not any(column["name"] == "auto_number_counter" for column in sa.inspect(connection).get_columns(DATASET_DEFINITIONS.name)):
                            connection.exec_driver_sql("ALTER TABLE superstep_dataset_definitions ADD COLUMN auto_number_counter BIGINT NOT NULL DEFAULT 0")
                        dataset_migrate_receipts(connection, postgres)
                        if not any(column["name"] == "formula_errors" for column in sa.inspect(connection).get_columns(DATASET_ROWS.name)):
                            connection.exec_driver_sql("ALTER TABLE superstep_dataset_rows ADD COLUMN formula_errors JSON")
                        insert = postgres_insert if postgres else sqlite_insert
                        for name in sorted(ids, key=ids.get):
                            connection.execute(insert(DATASET_DEFINITIONS).values(dataset_id=ids[name], contract=contracts[name])
                                               .on_conflict_do_nothing(index_elements=[DATASET_DEFINITIONS.c.dataset_id]))
                        dataset_lock(connection, ids.values())
                    else:
                        dataset_check_storage(connection, binding, relations=any(dataset_relation_targets(name) for name in ids))
                    links = []
                    for name, dataset_id in ids.items():
                        dataset_check_schema(connection, dataset_id, name, contracts[name])
                        columns = contracts[name]["columns"]
                        formulas = dataset_formulas(columns)
                        if create:
                            links.extend(dataset_restore_snapshot(connection, dataset_id, name, columns, formulas))
                    # All selected rows exist before inserting edges, even for cyclic binding dependencies.
                    for dataset_id, row_id, field, target_dataset_id, target_row_id in links:
                        dataset_require_target(connection, target_dataset_id, target_row_id)
                        dataset_set_edge(connection, dataset_id, row_id, field, target_dataset_id, target_row_id)
            except sa.exc.SQLAlchemyError:
                raise AppError("DATASET_STORAGE_ERROR", binding=binding) from None


def dataset_migrate_receipts(connection, postgres: bool) -> None:
    receipts = DATASET_RECEIPTS
    if any(column["name"] == "created" for column in sa.inspect(connection).get_columns(receipts.name)):
        return
    if postgres:
        connection.exec_driver_sql("LOCK TABLE superstep_dataset_receipts IN ACCESS EXCLUSIVE MODE")
        if any(column["name"] == "created" for column in sa.inspect(connection).get_columns(receipts.name)):
            return
    connection.exec_driver_sql(
        "ALTER TABLE superstep_dataset_receipts ADD COLUMN created DOUBLE PRECISION NOT NULL DEFAULT 0"
    )
    key = (receipts.c.dataset_id, receipts.c.operation_id)
    base = sa.select(*key, receipts.c.result).order_by(*key).limit(200)
    batch = base
    now = dataset_now()
    while rows := connection.execute(batch).all():
        for dataset_id, operation_id, result in rows:
            legacy = result.get("row")
            if legacy is not None:
                result = {"row_id": legacy["id"], "revision": legacy["revision"], "inserted": result["inserted"]}
            connection.execute(receipts.update().where(
                key[0] == dataset_id, key[1] == operation_id,
            ).values(result=result, created=now))
        batch = base.where(sa.tuple_(*key) > sa.tuple_(*rows[-1][:2]))


def dataset_expire_receipts(connection, dataset_id: str) -> None:
    try:
        days = max(1, int(os.getenv("STUDIO_DATASET_RECEIPT_DAYS", "30")))
    except ValueError:
        days = 30
    connection.execute(DATASET_RECEIPTS.delete().where(
        DATASET_RECEIPTS.c.dataset_id == dataset_id, DATASET_RECEIPTS.c.created < dataset_now() - days * 86400,
    ))


'''
