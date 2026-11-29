"""Standalone Python Dataset runtime embedded in the exported graph."""
from inspect import getsource

from ..core import dataset_filters, dataset_formula, dataset_rules, dataset_types
from ..schemas import dataset
from .dataset_nodes import INPUTS


def python_standalone() -> str:
    # Keep the generated value and request contract identical to the connected API.
    operation_inputs = {operation: sorted(args) for operation, args in INPUTS.items()}
    shared = [
        getsource(dataset_types).split("from .errors import AppError\n", 1)[1],
        getsource(dataset_filters).split("from .dataset_types import COLUMN_KEY_PATTERN, FILTER_OPERATORS\n", 1)[1],
        getsource(dataset_rules).split("from .errors import AppError\n", 1)[1],
        getsource(dataset_formula).split("CellValue, DatasetValue\n", 1)[1],
        "ColumnKey = Annotated[str, Field(pattern=COLUMN_KEY_PATTERN)]",
        f"DATASET_OPERATION_INPUTS = {operation_inputs!r}",
        "RowValues = Annotated[dict[ColumnKey, DatasetValue], Field(max_length=100)]",
        *(getsource(cls) for cls in (dataset.DatasetFilter, dataset.DatasetSort, dataset.DatasetRowQuery,
                                     dataset.DatasetQueryFilter, dataset.DatasetFilterRule, dataset.DatasetFilterGroup,
                                     dataset.DatasetFilterQuery, dataset.DatasetGroupedRowQuery, dataset.DatasetSummaryQuery,
                                     dataset.DatasetAggregateQuery, dataset.DatasetRowIn, dataset.DatasetRowUpsert)),
    ]
    return "\n".join((IMPORTS, *shared, STANDALONE))


IMPORTS = r'''
# --- Standalone Dataset storage --------------------------------------------------------------------------------
import json
import math
import operator
import re
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import time as dataset_now
from typing import Annotated, Literal, TypeAlias, get_args
from urllib.parse import urlsplit

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy.dialects.postgresql import JSONB, insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert


class AppError(RuntimeError):
    def __init__(self, code: str, **details):
        self.code = code
        super().__init__(f"{code}: " + ", ".join(f"{key}={value}" for key, value in details.items()) if details else code)
'''

STANDALONE = r'''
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


def dataset_column(columns: dict, field: str) -> dict:
    if field not in columns:
        raise AppError("DATASET_COLUMN_NOT_FOUND", field=field)
    return columns[field]


def dataset_normalize(column: dict, value, *, required: bool | None = None, validate_rule: bool = True):
    normalized = normalize_cell(column["key"], column["kind"], value, column["options"],
                                required=column["required"] if required is None else required)
    return enforce_rules(column["key"], normalized, column.get("validation_rules")) if validate_rule else normalized


def dataset_require_target(connection, dataset_id: str, row_id: str | None) -> None:
    if row_id is not None and connection.scalar(sa.select(DATASET_ROWS.c.id).where(
        DATASET_ROWS.c.dataset_id == dataset_id, DATASET_ROWS.c.id == row_id,
    )) is None:
        raise AppError("DATASET_RELATION_TARGET_INVALID")


def dataset_set_edge(connection, dataset_id: str, row_id: str, field: str, target_dataset_id: str,
                     target_row_id: str | None) -> bool:
    edges = DATASET_EDGES
    key = (edges.c.dataset_id == dataset_id, edges.c.row_id == row_id, edges.c.field == field)
    current = connection.scalar(sa.select(edges.c.target_row_id).where(*key))
    if current == target_row_id:
        return False
    if target_row_id is None:
        connection.execute(edges.delete().where(*key))
    elif current is None:
        connection.execute(edges.insert().values(dataset_id=dataset_id, row_id=row_id, field=field,
                                                 target_dataset_id=target_dataset_id, target_row_id=target_row_id))
    else:
        connection.execute(edges.update().where(*key).values(target_row_id=target_row_id))
    return True


def dataset_row_payload(row, fields: list[str], columns: dict) -> dict:
    values = {}
    for field in fields:
        kind = columns[field]["kind"]
        stamp = row.created if kind == "created_time" else row.updated
        if kind == "relation":
            values[field] = row[f"_relation_{field}"]
        elif kind in SYSTEM_TIME_KINDS:
            values[field] = dataset_timestamp(stamp)
        else:
            values[field] = row["values"].get(field)
    errors = {field: reason for field, reason in (row.formula_errors or {}).items() if field in values}
    return {"id": row.id, "revision": row.revision, "created": row.created, "updated": row.updated,
            "values": values, **({"formula_errors": errors} if errors else {})}


def dataset_expression(column: dict, postgres: bool):
    kind = column["kind"]
    if kind == "relation":
        edges = DATASET_EDGES
        return sa.select(edges.c.target_row_id).where(
            edges.c.dataset_id == DATASET_ROWS.c.dataset_id, edges.c.row_id == DATASET_ROWS.c.id,
            edges.c.field == column["key"],
        ).correlate(DATASET_ROWS).scalar_subquery().collate("C" if postgres else "BINARY")
    if kind in SYSTEM_TIME_KINDS:
        stamp = DATASET_ROWS.c.created if kind == "created_time" else DATASET_ROWS.c.updated
        return sa.func.floor(stamp * 1000)
    value = DATASET_ROWS.c["values"][column["key"]]
    if kind == "number":
        return value.as_float()
    if kind == "auto_number":
        return value.as_integer()
    if kind == "boolean":
        return value.as_boolean()
    return value.as_string().collate("C" if postgres else "BINARY")


def dataset_fold(expression, connection):
    if connection.dialect.name != "postgresql":
        return getattr(sa.func, TEXT_FOLD_FUNCTION)(expression)
    marker = "dataset_fold_collation"
    if marker not in connection.info:
        names = set(connection.execute(sa.text(
            "SELECT collname FROM pg_collation WHERE collname IN ('und-x-icu', 'pg_c_utf8')"
        )).scalars())
        connection.info[marker] = next((name for name in ("und-x-icu", "pg_c_utf8") if name in names), None)
    collation = connection.info[marker]
    return sa.func.lower(expression.collate(collation) if collation else expression.collate("default")).collate("C")


def dataset_contains(expression, value: str, connection):
    position = sa.func.strpos if connection.dialect.name == "postgresql" else sa.func.instr
    return position(dataset_fold(expression, connection), dataset_fold(sa.literal(value), connection)) > 0


def dataset_filter(columns, rule, dataset_id, connection):
    if isinstance(rule, DatasetFilterGroup):
        combine = sa.or_ if rule.conjunction == "or" else sa.and_
        return combine(*(dataset_filter(columns, child, dataset_id, connection) for child in rule.children))
    postgres = connection.dialect.name == "postgresql"
    column = dataset_column(columns, rule.field)
    kind = column["kind"]
    expression = dataset_expression(column, postgres)
    op, value = rule.op, rule.value
    if op not in filter_operators(kind):
        raise AppError("DATASET_FILTER_INVALID", field=rule.field)
    if op in {"is_null", "not_null"}:
        if value is not None:
            raise AppError("DATASET_FILTER_INVALID", field=rule.field)
        return expression.is_(None) if op == "is_null" else expression.is_not(None)
    if op in {"contains", "not_contains"}:
        if not isinstance(value, str) or not 0 < len(value) <= 120 or INVALID_TEXT.search(value):
            raise AppError("DATASET_FILTER_INVALID", field=rule.field)
        contains = dataset_contains(expression, value, connection)
        return contains if op == "contains" else sa.or_(expression.is_(None), ~contains)
    if op in LIST_FILTERS:
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_FILTER_VALUES:
            raise AppError("DATASET_FILTER_INVALID", field=rule.field)
        if kind == "multi_select":
            normalized = dataset_normalize(column, value, required=True, validate_rule=False)
            data = DATASET_ROWS.c["values"][column["key"]]
            if postgres:
                matches = [sa.cast(data, JSONB).contains([item]) for item in normalized]
            else:
                members = sa.func.json_each(data).table_valued("value", joins_implicitly=True)
                matches = [sa.select(1).select_from(members).where(members.c.value == item).exists() for item in normalized]
            return (sa.and_ if op == "contains_all" else sa.or_)(*matches)
        value = [dataset_normalize(column, item, required=True, validate_rule=False) for item in value]
    else:
        value = dataset_normalize(column, value, required=True, validate_rule=False)
    if op in {"eq", "in"} and column["unique"]:
        hashes = [key_digest(item) for item in value] if op == "in" else [key_digest(value)]
        ids = sa.select(DATASET_KEYS.c.row_id).where(DATASET_KEYS.c.dataset_id == dataset_id,
                                                     DATASET_KEYS.c.field == rule.field, DATASET_KEYS.c.digest.in_(hashes))
        return DATASET_ROWS.c.id.in_(ids)
    if kind in SYSTEM_TIME_KINDS:
        value = [timestamp_millis(item) for item in value] if op in LIST_FILTERS else timestamp_millis(value)
    if op == "in":
        return expression.in_(value)
    if op == "not_in":
        return sa.or_(expression.is_(None), expression.not_in(value))
    if op == "ne":
        return expression.is_distinct_from(value)
    compare = {"eq": expression.__eq__, "lt": expression.__lt__,
               "lte": expression.__le__, "gt": expression.__gt__, "gte": expression.__ge__}
    return compare[op](value)


def dataset_filtered_query(connection, query, dataset_id, columns, params):
    postgres = connection.dialect.name == "postgresql"
    if params.filter_tree is not None:
        query = query.where(dataset_filter(columns, params.filter_tree, dataset_id, connection))
    elif params.filters:
        combine = sa.or_ if params.filter_mode == "or" else sa.and_
        query = query.where(combine(*(dataset_filter(columns, rule, dataset_id, connection) for rule in params.filters)))
    if params.search:
        if INVALID_TEXT.search(params.search):
            raise AppError("DATASET_FILTER_INVALID", field="search")
        terms = [dataset_contains(dataset_expression(column, postgres), params.search, connection)
                 for column in columns.values() if column["kind"] in TEXT_KINDS]
        query = query.where(sa.or_(*terms) if terms else sa.false())
    return query


def dataset_aggregate(connection, query, dataset_id, columns, fields, arguments):
    params = DatasetAggregateQuery.model_validate(arguments)
    if set(params.summaries) - set(fields) or (params.group_by is not None and params.group_by not in fields):
        raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
    query = dataset_filtered_query(connection, query, dataset_id, columns, params)
    postgres = connection.dialect.name == "postgresql"
    total = sa.func.count()
    metrics = []
    for key, operation in params.summaries.items():
        column = dataset_column(columns, key)
        if operation not in summary_functions(column["kind"]):
            raise AppError("DATASET_SUMMARY_INVALID", field=key)
        value = dataset_expression(column, postgres)
        filled = sa.func.count(value)
        metrics.append({
            "count": filled, "empty_count": total - filled,
            "empty_percent": 100.0 * (total - filled) / sa.func.nullif(total, 0),
            "unique_count": sa.func.count(value.distinct()),
            "sum": sa.func.sum(value), "avg": sa.func.avg(value), "min": sa.func.min(value), "max": sa.func.max(value),
        }[operation])
    group = dataset_expression(columns[params.group_by], postgres) if params.group_by else sa.literal(None)
    statement = query.with_only_columns(group, total, *metrics)
    if params.group_by:
        statement = statement.group_by(group).order_by(total.desc(), group.asc().nulls_last()).limit(MAX_AGGREGATE_GROUPS + 1)
    result = connection.execute(statement).all()
    output = []
    for group_value, count, *values in result[:MAX_AGGREGATE_GROUPS]:
        if group_value is not None and columns[params.group_by]["kind"] in SYSTEM_TIME_KINDS:
            group_value = dataset_timestamp(group_value / 1000)
        output.append({"group": group_value, "total": count, "values": {
            key: dataset_timestamp(value / 1000) if value is not None and op in {"min", "max"}
            and columns[key]["kind"] in SYSTEM_TIME_KINDS else value
            for (key, op), value in zip(params.summaries.items(), values, strict=True)
        }})
    return {"group_by": params.group_by, "groups": output, "truncated": len(result) > MAX_AGGREGATE_GROUPS}


def dataset_find(connection, query, dataset_id: str, columns: dict, fields: list[str], arguments: dict) -> dict:
    params = DatasetGroupedRowQuery.model_validate(arguments)
    postgres = connection.dialect.name == "postgresql"
    query = dataset_filtered_query(connection, query, dataset_id, columns, params)
    order = []
    for sort in params.sorts or []:
        column = dataset_column(columns, sort.field)
        expr = dataset_expression(column, postgres)
        keys = [expr] if column["kind"] in {"number", "boolean", "auto_number"} | SYSTEM_TIME_KINDS else [dataset_fold(expr, connection), expr]
        order.extend((key.desc() if sort.descending else key.asc()).nulls_last() for key in keys)
    query = query.order_by(*(order or [DATASET_ROWS.c.created]), DATASET_ROWS.c.id)
    rows = connection.execute(query.offset(params.offset).limit(params.limit + 1)).mappings()
    items, remaining = [], MAX_PAGE_BYTES
    for row in rows:
        if len(items) == params.limit:
            return {"items": items, "next_offset": params.offset + len(items), "schema_revision": 1}
        item = dataset_row_payload(row, fields, columns)
        remaining -= dataset_size(item)
        if remaining < 0:
            return {"items": items, "next_offset": params.offset + len(items), "schema_revision": 1}
        items.append(item)
    return {"items": items, "next_offset": None, "schema_revision": 1}


def dataset_write(connection, query, dataset_id: str, columns: dict, operation: str, fields: list[str],
                  arguments: dict, operation_id: str) -> dict:
    if not isinstance(operation_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", operation_id):
        raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
    schema = DatasetRowUpsert if operation == "upsert_row" else DatasetRowIn
    request = schema.model_validate(arguments)
    for field in request.values:
        if dataset_read_only(dataset_column(columns, field)):
            raise AppError("DATASET_COLUMN_READ_ONLY", field=field)
    incoming = {key: dataset_normalize(dataset_column(columns, key), value) for key, value in request.values.items()}
    links = {field: incoming.pop(field) for field in request.values if columns[field]["kind"] == "relation"}
    key = request.key if operation == "upsert_row" else None
    if key and (not dataset_column(columns, key)["unique"] or incoming.get(key) is None):
        raise AppError("DATASET_UPSERT_KEY_INVALID", field=key)
    fingerprint = write_fingerprint({"operation": operation, "fields": fields, "arguments": request.model_dump()})
    receipts = DATASET_RECEIPTS
    previous = connection.execute(sa.select(receipts).where(receipts.c.dataset_id == dataset_id,
                                                             receipts.c.operation_id == operation_id)).mappings().one_or_none()
    if previous is not None:
        if previous.fingerprint != fingerprint:
            raise AppError("DATASET_RECEIPT_CONFLICT")
        result = previous.result
        row = connection.execute(query.where(DATASET_ROWS.c.id == result["row_id"])).mappings().one_or_none()
        outcome = dataset_row_payload(row, fields, columns) if row is not None and fields else {
            "id": result["row_id"], "revision": row.revision if row is not None else result["revision"],
        }
        return {"row": outcome, "inserted": result["inserted"]}
    for field, target in links.items():
        dataset_require_target(connection, columns[field]["relation"]["target_dataset_id"], target)
    row = None
    keys = DATASET_KEYS
    if key:
        row_id = connection.scalar(sa.select(keys.c.row_id).where(keys.c.dataset_id == dataset_id,
                                   keys.c.field == key, keys.c.digest == key_digest(incoming[key])))
        if row_id:
            row = connection.execute(query.where(DATASET_ROWS.c.id == row_id)).mappings().one()
    if row is None:
        count = connection.scalar(sa.select(sa.func.count()).select_from(DATASET_ROWS).where(DATASET_ROWS.c.dataset_id == dataset_id))
        if count >= MAX_DATASET_ROWS:
            raise AppError("DATASET_ROW_LIMIT", max=MAX_DATASET_ROWS)
        values = {field: incoming[field] if field in incoming else dataset_normalize(column, column["default"])
                  for field, column in columns.items() if column["kind"] != "relation" and not dataset_read_only(column)}
        definitions = DATASET_DEFINITIONS
        auto_columns = [field for field, column in columns.items() if column["kind"] == "auto_number"]
        if auto_columns:
            number = connection.scalar(definitions.update().where(definitions.c.dataset_id == dataset_id)
                                       .values(auto_number_counter=definitions.c.auto_number_counter + 1)
                                       .returning(definitions.c.auto_number_counter))
            values.update(dict.fromkeys(auto_columns, number))
    else:
        values = {**row["values"], **incoming}
    values, errors = materialize_formulas(dataset_formulas(columns), values)
    if dataset_size(values) > MAX_ROW_BYTES:
        raise AppError("DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES)
    now = dataset_now()
    row_id = row.id if row is not None else uuid.uuid4().hex
    values_changed = row is None or values != row["values"] or errors != row.formula_errors
    if row is None:
        connection.execute(DATASET_ROWS.insert().values(dataset_id=dataset_id, id=row_id, values=values,
                                                        formula_errors=errors, revision=1, created=now, updated=now))
    links_changed = False
    for field, target in links.items():
        if dataset_set_edge(connection, dataset_id, row_id, field, columns[field]["relation"]["target_dataset_id"], target):
            links_changed = True
    if row is not None and (values_changed or links_changed):
        connection.execute(DATASET_ROWS.update().where(DATASET_ROWS.c.dataset_id == dataset_id, DATASET_ROWS.c.id == row_id)
                           .values(values=values, formula_errors=errors, revision=row.revision + 1, updated=now))
    if row is not None and values_changed:
        connection.execute(keys.delete().where(keys.c.dataset_id == dataset_id, keys.c.row_id == row_id))
    entries = [{"dataset_id": dataset_id, "field": field, "digest": key_digest(values[field]), "row_id": row_id}
               for field, column in columns.items() if column["unique"] and values.get(field) is not None]
    if entries and values_changed:
        try:
            connection.execute(keys.insert(), entries)
        except sa.exc.IntegrityError:
            raise AppError("DATASET_UNIQUE_CONFLICT") from None
    stored = connection.execute(query.where(DATASET_ROWS.c.id == row_id)).mappings().one()
    # An empty field list asks for identifiers only, the shape a write-only connected token receives.
    outcome = dataset_row_payload(stored, fields, columns) if fields else {"id": stored["id"], "revision": stored["revision"]}
    result = {"row": outcome, "inserted": row is None}
    connection.execute(receipts.insert().values(dataset_id=dataset_id, operation_id=operation_id,
                                                fingerprint=fingerprint, created=now,
                                                result={"row_id": row_id, "revision": stored.revision, "inserted": row is None}))
    return result


def dataset_delete(connection, query, dataset_id: str, columns: dict, fields: list[str], arguments: dict,
                   operation_id: str) -> dict:
    if not isinstance(operation_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", operation_id):
        raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
    by_id = set(arguments) == {"row_id"}
    if not by_id and set(arguments) != {"key", "value"}:
        raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
    keys = DATASET_KEYS
    if by_id:
        row_id = arguments["row_id"]
        if not isinstance(row_id, str) or not 0 < len(row_id) <= 100:
            raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
        target = {"row_id": row_id, "key": None, "value": None}
    else:
        key, value = arguments["key"], arguments["value"]
        if not isinstance(key, str):
            raise AppError("DATASET_UPSERT_KEY_INVALID", field=key)
        column = dataset_column(columns, key)
        if not column["unique"] or isinstance(value, (dict, list)):
            raise AppError("DATASET_UPSERT_KEY_INVALID", field=key)
        value = dataset_normalize(column, value, required=False)
        if value is None:
            raise AppError("DATASET_UPSERT_KEY_INVALID", field=key)
        target = {"row_id": None, "key": key, "value": value}
    fingerprint = write_fingerprint({"operation": "delete_row", "fields": fields, "arguments": target})
    receipts = DATASET_RECEIPTS
    previous = connection.execute(sa.select(receipts).where(receipts.c.dataset_id == dataset_id,
                                                             receipts.c.operation_id == operation_id)).mappings().one_or_none()
    if previous is not None:
        if previous.fingerprint != fingerprint:
            raise AppError("DATASET_RECEIPT_CONFLICT")
        return previous.result
    if not by_id:
        row_id = connection.scalar(sa.select(keys.c.row_id).where(keys.c.dataset_id == dataset_id,
                                   keys.c.field == target["key"], keys.c.digest == key_digest(target["value"])))
    row = connection.execute(query.where(DATASET_ROWS.c.id == row_id)).mappings().one_or_none() if row_id else None
    if row is None:
        raise AppError("DATASET_ROW_NOT_FOUND")  # a missed delete stores no receipt
    if sa.inspect(connection).has_table(DATASET_EDGES.name):
        edges = DATASET_EDGES
        if connection.scalar(sa.select(edges.c.row_id).where(
            edges.c.target_dataset_id == dataset_id, edges.c.target_row_id == row.id,
        ).limit(1)) is not None:
            raise AppError("DATASET_RELATION_REFERENCED")
        connection.execute(edges.delete().where(edges.c.dataset_id == dataset_id, edges.c.row_id == row.id))
    connection.execute(keys.delete().where(keys.c.dataset_id == dataset_id, keys.c.row_id == row.id))
    connection.execute(DATASET_ROWS.delete().where(DATASET_ROWS.c.dataset_id == dataset_id, DATASET_ROWS.c.id == row.id))
    result = {"row_id": row.id, "deleted": True}
    connection.execute(receipts.insert().values(dataset_id=dataset_id, operation_id=operation_id,
                                                fingerprint=fingerprint, result=result, created=dataset_now()))
    return result


def dataset_standalone(binding: str, backend: str, operation: str, fields: list[str], arguments: dict,
                       operation_id: str | None) -> dict:
    allowed = DATASET_OPERATION_INPUTS.get(operation)
    if (allowed is None or not isinstance(arguments, dict) or set(arguments) - set(allowed)
            or (not fields and operation not in {"insert_row", "upsert_row"}) or len(fields) != len(set(fields))):
        raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
    try:
        with dataset_storage_groups(dataset_dependency_closure(binding), setup=False) as groups:
            (engine, ids), = groups
            dataset_id = ids[binding]
            contracts = {name: dataset_local_contract(name, ids) for name in ids}
            columns = contracts[binding]["columns"]
            for field in fields:
                dataset_column(columns, field)
            with engine.begin() as connection:
                write = operation in {"insert_row", "upsert_row", "delete_row"}
                dataset_check_storage(connection, binding, relations=bool(dataset_relation_targets(binding)))
                if write:
                    # Serialize target deletion with link changes before reading the receipt or any rows.
                    dataset_lock(connection, ids.values())
                    dataset_expire_receipts(connection, dataset_id)
                for name, current_id in ids.items():
                    dataset_check_schema(connection, current_id, name, contracts[name])
                projections = [dataset_expression(columns[field], backend == "postgresql").label(f"_relation_{field}")
                               for field in fields if columns[field]["kind"] == "relation"]
                query = sa.select(DATASET_ROWS, *projections).where(DATASET_ROWS.c.dataset_id == dataset_id)
                if operation == "delete_row":
                    return dataset_delete(connection, query, dataset_id, columns, fields, arguments, operation_id)
                if write:
                    return dataset_write(connection, query, dataset_id, columns, operation, fields, arguments, operation_id)
                if operation == "aggregate_rows":
                    return dataset_aggregate(connection, query, dataset_id, columns, fields, arguments)
                if operation == "find_rows":
                    return dataset_find(connection, query, dataset_id, columns, fields, arguments)
                if operation == "get_row":
                    row_id = arguments.get("row_id")
                    if set(arguments) != {"row_id"} or not isinstance(row_id, str) or not 0 < len(row_id) <= 100:
                        raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
                    row = connection.execute(query.where(DATASET_ROWS.c.id == row_id)).mappings().one_or_none()
                    if row is None:
                        raise AppError("DATASET_ROW_NOT_FOUND")
                    return dataset_row_payload(row, fields, columns)
                raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
    except ValidationError:
        raise AppError("DATASET_NODE_ARGUMENTS_INVALID") from None
    except sa.exc.SQLAlchemyError:
        raise AppError("DATASET_STORAGE_ERROR", binding=binding) from None
'''
