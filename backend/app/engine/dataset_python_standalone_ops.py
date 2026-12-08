"""Standalone Python Dataset query, filter, aggregate, write, and delete operations."""

STANDALONE_OPS = r'''def dataset_column(columns: dict, field: str) -> dict:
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
