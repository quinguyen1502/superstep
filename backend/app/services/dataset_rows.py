from time import time

from ..core import config
from ..core.dataset_filters import LIST_FILTERS, MAX_FILTER_VALUES
from ..core.dataset_formula import materialize_formulas
from ..core.dataset_rules import enforce_rules
from ..core.dataset_types import INVALID_TEXT, MAX_AGGREGATE_GROUPS, MAX_DATASET_ROWS, MAX_PAGE_BYTES, MAX_ROW_BYTES, SYSTEM_TIME_KINDS, TEXT_KINDS, dataset_timestamp, dataset_size, filter_operators, normalize_cell, summary_functions
from ..core.errors import AppError
from ..models.dataset import Dataset, DatasetColumn, DatasetRow
from ..repositories.dataset_rows import ConnectedWrite, DatasetRowRepository, RelationAccess, RowFilter, RowFilterGroup, WorkflowWrite
from .dataset_service import DatasetService, _compile_formulas, require_relation_enabled

def _active_columns(dataset: Dataset) -> dict[str, DatasetColumn]:
    return {column.key: column for column in dataset.columns if not column.archived}


def _column(columns: dict[str, DatasetColumn], field: str) -> DatasetColumn:
    if field not in columns:
        raise AppError("DATASET_COLUMN_NOT_FOUND", details={"field": field})
    return columns[field]


def _normalize(column: DatasetColumn, value, *, required: bool | None = None, enforce: bool = True):
    value = normalize_cell(column.key, column.kind, value, column.options,
                           required=column.required if required is None else required)
    return enforce_rules(column.key, value, column.validation_rules) if enforce else value


def _write_value(columns, field, value):
    column = _column(columns, field)
    if column.read_only:
        raise AppError("DATASET_COLUMN_READ_ONLY", field=field, details={"field": field})
    return _normalize(column, value)


def _has_relations(columns: dict[str, DatasetColumn]) -> bool:
    return any(column.kind == "relation" for column in columns.values())


def _row_values(row: DatasetRow, columns) -> dict:
    targets = {edge.field: edge.target_row_id for edge in row.relation_edges} if _has_relations(columns) else {}
    return {
        key: dataset_timestamp(row.created if column.kind == "created_time" else row.updated)
        if column.kind in SYSTEM_TIME_KINDS
        else targets.get(key) if column.kind == "relation" else row.values.get(key)
        for key, column in columns.items()
    }


def _formula_diagnostics(row: DatasetRow, columns) -> dict:
    visible = {field: reason for field, reason in (row.formula_errors or {}).items() if field in columns}
    return {"formula_errors": visible} if visible else {}


def _response(row: DatasetRow, columns) -> dict:
    return {
        "id": row.id, "revision": row.revision, "created": row.created, "updated": row.updated,
        "values": _row_values(row, columns),
        **_formula_diagnostics(row, columns),
    }


def _write_result(row: DatasetRow, inserted: bool, projection) -> dict:
    """The one insert/upsert outcome shape. `projection` is None for a caller that may not read values."""
    # An identifier-only replay can refer to a row that has since been deleted.
    if projection is None or row.values is None:
        return {"row": {"id": row.id, "revision": row.revision}, "inserted": inserted}
    return {"row": _response(row, projection), "inserted": inserted}


def _write_projection(columns: dict[str, DatasetColumn], fields: list[str] | None, readable: bool):
    """Resolve the output projection of a write before anything is stored.

    A caller without read permission never receives cell values, so a requested projection is refused
    instead of being silently dropped. An empty field list asks for identifiers only.
    """
    if not readable:
        if fields:
            raise AppError("DATASET_GRANT_DENIED")
        return None
    if fields is not None and not fields:
        return None
    return _projection(columns, fields)


def _projection(columns: dict[str, DatasetColumn], fields: list[str] | None):
    return columns if fields is None else {field: _column(columns, field) for field in fields}


def _filter(columns: dict[str, DatasetColumn], field: str, op: str, value) -> RowFilter:
    column = _column(columns, field)
    if op not in filter_operators(column.kind):
        raise AppError("DATASET_FILTER_INVALID", field=field)
    if op in {"is_null", "not_null"}:
        if value is not None:
            raise AppError("DATASET_FILTER_INVALID", field=field)
    elif op in {"contains", "not_contains"}:
        if not isinstance(value, str) or not 0 < len(value) <= 120 or INVALID_TEXT.search(value):
            raise AppError("DATASET_FILTER_INVALID", field=field)
    elif op in {"contains_any", "contains_all"}:
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_FILTER_VALUES:
            raise AppError("DATASET_FILTER_INVALID", field=field)
        value = _normalize(column, value, required=True)
    elif op in LIST_FILTERS:
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_FILTER_VALUES:
            raise AppError("DATASET_FILTER_INVALID", field=field)
        value = [_normalize(column, item, required=True, enforce=False) for item in value]
    else:
        value = _normalize(column, value, required=True, enforce=False)
    return RowFilter(column, op, value)


def _filter_predicate(columns, spec: dict, path: tuple[int, ...], *, grouped: bool = False):
    if spec.get("type") == "group":
        children = [_filter_predicate(columns, child, (*path, index), grouped=True)
                    for index, child in enumerate(spec["children"], 1)]
        return RowFilterGroup(spec["conjunction"], children)
    field = spec["field"]
    try:
        return _filter(columns, field, spec["op"], spec.get("value"))
    except AppError as exc:
        details = {"field": field, "position": path[-1]}
        if grouped:
            details["group"] = ".".join(map(str, path[:-1])) or "root"
        label = field if not grouped else f"{field} (group {details['group']}, rule {path[-1]})"
        raise AppError("DATASET_FILTER_INVALID", field=label, details=details) from exc


def _query_predicates(columns, filters, filter_tree, search):
    if search and INVALID_TEXT.search(search):
        raise AppError("DATASET_FILTER_INVALID", field="search")
    predicates = ([_filter_predicate(columns, filter_tree, (), grouped=True)] if filter_tree is not None
                  else [_filter_predicate(columns, spec, (index,)) for index, spec in enumerate(filters, 1)])
    return predicates, [column for column in columns.values() if column.kind in TEXT_KINDS]


def _summary_metrics(columns, summaries):
    metrics = []
    for field, operation in summaries.items():
        column = _column(columns, field)
        if operation not in summary_functions(column.kind):
            raise AppError("DATASET_SUMMARY_INVALID", field=field, details={"field": field, "operation": operation})
        metrics.append((column, operation))
    return metrics


class DatasetRowService:
    def __init__(self, datasets: DatasetService, rows: DatasetRowRepository):
        self.datasets, self.rows = datasets, rows

    def preview_formula(self, uid: str, dataset_id: str, *, column: dict, revision: int,
                        row_id: str | None, sample: dict) -> dict:
        dataset = self.datasets.prepare_formula_preview(uid, dataset_id, column=column, revision=revision)
        formulas = _compile_formulas(dataset)
        columns = _active_columns(dataset)
        key = column["key"]
        dependencies = {key}
        for output, formula in reversed(formulas.items()):
            if output in dependencies:
                dependencies.update(formula.dependencies)
        inputs = [name for name, field in columns.items() if name in dependencies and not field.read_only]
        if row_id is not None:
            row = self.rows.get(dataset.id, row_id)
            if row is None:
                raise AppError("DATASET_ROW_NOT_FOUND")
            values = row.values
        else:
            values = {name: columns[name].default_value for name in inputs}
            for name, value in sample.items():
                if name not in inputs:
                    raise AppError("DATASET_COLUMN_NOT_FOUND", field=name)
                values[name] = _normalize(columns[name], value, required=False)
        computed, errors = materialize_formulas(formulas, values)
        return {"value": computed[key], "inputs": inputs, "error": (errors or {}).get(key)}

    def expire_receipts(self) -> int:
        return self.rows.expire_receipts(time() - config.dataset_receipt_days() * 86400)

    def _read_definition(self, uid: str, dataset_id: str, schema_revision: int | None):
        dataset = self.datasets.definition(uid, dataset_id)
        if schema_revision is not None and dataset.revision != schema_revision:
            raise AppError("DATASET_SCHEMA_CONFLICT")
        return dataset

    def get(self, uid: str, dataset_id: str, row_id: str, *, fields: list[str] | None = None, schema_revision: int | None = None) -> dict:
        dataset = self._read_definition(uid, dataset_id, schema_revision)
        projection = _projection(_active_columns(dataset), fields)
        row = self.rows.get(dataset.id, row_id, include_relations=_has_relations(projection))
        if row is None:
            raise AppError("DATASET_ROW_NOT_FOUND")
        return _response(row, projection)

    @staticmethod
    def _relation_column(dataset: Dataset, key: str) -> DatasetColumn:
        column = _column(_active_columns(dataset), key)
        if column.kind != "relation":
            raise AppError("DATASET_COLUMN_NOT_FOUND")
        return column

    def relation_choices(self, uid: str, dataset_id: str, key: str, *, schema_revision: int,
                         search: str | None, row_ids: list[str], limit: int, offset: int) -> dict:
        source = self._read_definition(uid, dataset_id, schema_revision)
        relation = self._relation_column(source, key)
        target = self.datasets.repo.get(uid, relation.relation_target_id)
        if target is None or not source.same_scope(target):
            raise AppError("DATASET_RELATION_TARGET_INVALID")
        display = _active_columns(target).get(relation.relation_display_key)
        if display is None or display.kind not in TEXT_KINDS:
            raise AppError("DATASET_RELATION_TARGET_INVALID")
        if search and INVALID_TEXT.search(search):
            raise AppError("DATASET_FILTER_INVALID", field="search")
        rows = self.rows.relation_choices(uid, target, display, search=search, row_ids=row_ids,
                                         limit=limit + 1, offset=offset)
        items = [{"id": row_id, "label": label[:256] if label is not None else None} for row_id, label in rows[:limit]]
        return {"items": items, "next_offset": offset + limit if len(rows) > limit else None}

    def set_relation(self, uid: str, dataset_id: str, row_id: str, key: str, *,
                     target_row_id: str | None, revision: int, schema_revision: int) -> dict:
        dataset = self.datasets.editable_definition(uid, dataset_id, schema_revision)
        column = self._relation_column(dataset, key)
        if target_row_id is not None:
            require_relation_enabled()
        row, changed = self.rows.set_relation(uid, dataset, row_id, column, revision, target_row_id)
        if changed:
            self.datasets.notify_changed(dataset.id)
            self.datasets.audit.record(uid, "dataset.relation_update", "dataset", dataset.id,
                                       row_id=row.id, field=key, linked=target_row_id is not None)
        return {"id": row.id, "revision": row.revision, "target_row_id": target_row_id}

    def export_rows(self, uid: str, dataset_id: str, limit: int) -> list[dict]:
        """Rows the caller can read, for an explicit project snapshot. `limit` includes one extra probe row."""
        dataset = self._read_definition(uid, dataset_id, None)
        columns = _active_columns(dataset)
        rows = self.rows.query(
            dataset.id, filters=[], filter_mode="and", search=None, search_columns=[], sorts=[], limit=limit, offset=0,
            include_relations=_has_relations(columns),
        )
        return [_response(row, columns) for row in rows]

    def summarize(self, uid: str, dataset_id: str, *, filters: list[dict], filter_tree: dict | None,
                  filter_mode: str, search: str | None, summaries: dict[str, str],
                  schema_revision: int | None = None) -> dict:
        dataset = self._read_definition(uid, dataset_id, schema_revision)
        columns = _active_columns(dataset)
        predicates, search_columns = _query_predicates(columns, filters, filter_tree, search)
        result, = self.rows.summarize(dataset.id, filters=predicates, filter_mode=filter_mode, search=search,
                                      search_columns=search_columns, summaries=_summary_metrics(columns, summaries))
        return {"total": result["total"], "values": result["values"], "schema_revision": dataset.revision}

    def aggregate(self, uid: str, dataset_id: str, *, filters: list[dict], filter_tree: dict | None,
                  filter_mode: str, search: str | None, summaries: dict[str, str], group_by: str | None,
                  schema_revision: int | None = None) -> dict:
        dataset = self._read_definition(uid, dataset_id, schema_revision)
        columns = _active_columns(dataset)
        predicates, search_columns = _query_predicates(columns, filters, filter_tree, search)
        rows = self.rows.summarize(dataset.id, filters=predicates, filter_mode=filter_mode, search=search,
                                   search_columns=search_columns, summaries=_summary_metrics(columns, summaries),
                                   group_by=_column(columns, group_by) if group_by is not None else None)
        return {"group_by": group_by, "groups": rows[:MAX_AGGREGATE_GROUPS], "truncated": len(rows) > MAX_AGGREGATE_GROUPS}

    def groups(self, uid: str, dataset_id: str, *, filters: list[dict], filter_tree: dict | None,
               filter_mode: str, search: str | None, summaries: dict[str, str],
               group_by: str, offset: int, limit: int) -> dict:
        dataset = self._read_definition(uid, dataset_id, None)
        columns = _active_columns(dataset)
        predicates, search_columns = _query_predicates(columns, filters, filter_tree, search)
        grouping = self._grid_group_column(columns, group_by)
        groups = self.rows.summarize(dataset.id, filters=predicates, filter_mode=filter_mode, search=search,
                                     search_columns=search_columns, summaries=_summary_metrics(columns, summaries),
                                     group_by=grouping, group_offset=offset, group_limit=limit + 1)
        return {"groups": groups[:limit], "next_offset": offset + limit if len(groups) > limit else None,
                "schema_revision": dataset.revision}

    @staticmethod
    def _grid_group_column(columns: dict[str, DatasetColumn], key: str) -> DatasetColumn:
        column = _column(columns, key)
        if column.kind not in {"select", "boolean", "text", "date"}:
            raise AppError("DATASET_FILTER_INVALID", field=key)
        return column

    def query(self, uid: str, dataset_id: str, *, filters: list[dict], fields: list[str] | None,
              search: str | None, sort: str | None, descending: bool, limit: int, offset: int,
              filter_mode: str = "and", sorts: list[dict] | None = None, schema_revision: int | None = None,
              include_total: bool = False, filter_tree: dict | None = None,
              group_by: str | None = None, group=None) -> dict:
        dataset = self._read_definition(uid, dataset_id, schema_revision)
        columns = _active_columns(dataset)
        projection = _projection(columns, fields)
        if sorts is None:
            sorts = [{"field": sort, "descending": descending}] if sort else []
        predicates, search_columns = _query_predicates(columns, filters, filter_tree, search)
        if group_by is not None:
            column = self._grid_group_column(columns, group_by)
            within = _filter(columns, column.key, "is_null" if group is None else "eq", group)
            if predicates:
                predicates = [RowFilterGroup(filter_mode, predicates), within]
            else:
                predicates = [within]
            filter_mode = "and"
        rows, total = self.rows.query_page(
            dataset.id, filters=predicates, filter_mode=filter_mode, search=search,
            search_columns=search_columns,
            sorts=[(_column(columns, spec["field"]), spec["descending"]) for spec in sorts],
            limit=limit + 1, offset=offset, include_total=include_total, include_relations=_has_relations(projection),
        )
        items = []
        remaining = MAX_PAGE_BYTES
        for row in rows[:limit]:
            item = _response(row, projection)
            remaining -= dataset_size(item)
            if remaining < 0:
                break
            items.append(item)
        return {"items": items, "next_offset": offset + len(items) if len(items) < len(rows) else None,
                "schema_revision": dataset.revision,
                **({"total": min(total, MAX_DATASET_ROWS), "total_capped": total > MAX_DATASET_ROWS}
                   if total is not None else {})}

    def batch_update(self, uid: str, dataset_id: str, *, schema_revision: int, rows: list[dict],
                     append: list[dict] | None = None, remove: dict[str, int] | None = None) -> dict:
        dataset = self.datasets.editable_definition(uid, dataset_id, schema_revision)
        columns = _active_columns(dataset)
        issues, updates = [], {}
        for item in rows:
            cells = {}
            for field, value in item["values"].items():
                try:
                    cells[field] = _write_value(columns, field, value)
                except AppError as exc:
                    issues.append({"id": item["id"], "field": field, "error": exc.to_dict()})
            updates[item["id"]] = (item["revision"], cells)
        records = []
        for number, raw in enumerate(append or [], 1):
            record = {}
            for field in raw.keys() - columns.keys():
                issues.append({"index": number, "field": field, "error": AppError("DATASET_COLUMN_NOT_FOUND").to_dict()})
            for field, column in columns.items():
                try:
                    if field in raw:
                        record[field] = _write_value(columns, field, raw[field])
                    elif not column.read_only:
                        record[field] = _normalize(column, column.default_value)
                except AppError as exc:
                    issues.append({"index": number, "field": field, "error": exc.to_dict()})
            records.append(record)
        if issues:
            raise AppError("DATASET_BATCH_INVALID", details={"issues": issues})
        changed, added = self.rows.batch_update(uid, dataset, updates, records, remove or {})
        if changed or added or remove:
            self.datasets.notify_changed(dataset.id)
            self.datasets.audit.record(uid, "dataset.rows_batch_update", "dataset", dataset.id,
                                       rows=len(changed), cells=sum(len(item["previous"]) for item in changed),
                                       added=len(added), removed=len(remove or {}))
        return {"rows": changed, "schema_revision": dataset.revision, **({"added": added} if added else {})}

    def save(self, uid: str, dataset_id: str, *, values: dict, schema_revision: int | None,
             row_id: str | None = None, revision: int | None = None, key: str | None = None,
             fields: list[str] | None = None, workflow: WorkflowWrite | None = None, dry_run: bool = False,
             connected: ConnectedWrite | None = None, readable: bool = True,
             relation_access: RelationAccess | None = None) -> dict:
        dataset = self.datasets.editable_definition(uid, dataset_id, schema_revision)
        columns = _active_columns(dataset)
        projection = _write_projection(columns, fields, readable)
        incoming = {}
        relations = {}
        for field, value in values.items():
            column = _column(columns, field)
            if column.kind == "relation" and relation_access is not None:
                require_relation_enabled()
                relations[column] = _normalize(column, value)
            else:
                incoming[field] = _write_value(columns, field, value)
        include_relations = projection is not None and _has_relations(projection)
        match = None
        if key is not None:
            column = _column(columns, key)
            if not column.unique or incoming.get(key) is None:
                raise AppError("DATASET_UPSERT_KEY_INVALID", field=key)
            match = (key, incoming[key])

        def build(previous: dict | None) -> dict:
            result = dict(previous or {})
            for field, column in columns.items():
                if column.read_only:
                    continue
                if field in incoming:
                    result[field] = incoming[field]
                elif field not in result:
                    result[field] = _normalize(column, column.default_value) if previous is None else None
            return result

        if dry_run:
            if relations:
                self.rows.validate_relation_write(uid, dataset, relations, relation_access)
            found = self.rows.query(dataset.id, filters=[RowFilter(columns[key], "eq", match[1])], filter_mode="and",
                                    search=None, search_columns=[], sorts=[], limit=1, offset=0,
                                    include_relations=include_relations) if match else []
            current = found[0] if found else None
            values, errors = materialize_formulas(dataset.compile_formulas(), build(current.values if current is not None else None))
            if dataset_size(values) > MAX_ROW_BYTES:
                raise AppError("DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES)
            if projection is None:
                row = {"id": current.id if current is not None else None,
                       "revision": current.revision if current is not None else None}
            else:
                now = time()
                preview = DatasetRow(id=current.id if current is not None else None, values=values, formula_errors=errors,
                                     created=current.created if current is not None else now, updated=now,
                                     relation_edges=current.relation_edges if current is not None and include_relations else [])
                projected = _row_values(preview, projection)
                projected.update({column.key: link for column, link in relations.items() if column.key in projection})
                row = {"id": preview.id, "values": projected, **_formula_diagnostics(preview, projection)}
            return {"row": row, "inserted": current is None, "dry_run": True}

        row, inserted, replayed, changed = self.rows.save(
            uid, dataset, build, row_id=row_id, revision=revision, match=match, workflow=workflow, connected=connected,
            reveal=projection is not None and (workflow is not None or connected is not None),
            include_relations=include_relations, relations=relations, relation_access=relation_access,
        )
        if not replayed and changed:
            self.datasets.notify_changed(dataset.id)
            action = "dataset.row_insert" if inserted else "dataset.row_update"
            context = {"workflow_id": workflow.workflow_id, "run_id": workflow.run_id} if workflow else {}
            if connected:
                context.update(credential_id=connected.token_id, operation=connected.arguments["operation"])
            actor = (workflow.actor_id or uid) if workflow else uid
            self.datasets.audit.record(actor, action, "dataset", dataset.id, row_id=row.id, **context)
        return _write_result(row, inserted, projection)

    def delete_granted(self, uid: str, dataset_id: str, *, row_id: str | None = None, key: str | None = None,
                       value=None, schema_revision: int | None = None, fields: list[str] | None = None,
                       workflow: WorkflowWrite | None = None, dry_run: bool = False,
                       connected: ConnectedWrite | None = None) -> dict:
        dataset = self.datasets.editable_definition(uid, dataset_id, schema_revision)
        columns = _active_columns(dataset)
        if fields is not None:
            _projection(columns, fields)
        match = None
        if key is not None:
            column = _column(columns, key)
            if not column.unique or (value := _normalize(column, value, enforce=False)) is None:
                raise AppError("DATASET_UPSERT_KEY_INVALID", field=key)
            match = (key, value)
        if dry_run:
            found = self._granted_row_id(dataset, columns, row_id, match)
            if found is None:
                raise AppError("DATASET_ROW_NOT_FOUND")
            self.rows.require_removable(dataset.id, found)
            return {"row_id": found, "deleted": True, "dry_run": True}
        deleted_id, replayed = self.rows.remove(uid, dataset, row_id=row_id, match=match, workflow=workflow, connected=connected)
        if not replayed:
            self.datasets.notify_changed(dataset.id)
            context = {"workflow_id": workflow.workflow_id, "run_id": workflow.run_id} if workflow else {}
            if connected:
                context.update(credential_id=connected.token_id, operation="delete_row")
            actor = (workflow.actor_id or uid) if workflow else uid
            self.datasets.audit.record(actor, "dataset.row_delete", "dataset", dataset.id, row_id=deleted_id, **context)
        return {"row_id": deleted_id, "deleted": True}

    def _granted_row_id(self, dataset: Dataset, columns: dict, row_id: str | None, match: tuple[str, object] | None):
        if match is None:
            row = self.rows.get(dataset.id, row_id or "")
            return None if row is None else row.id
        field, value = match
        found = self.rows.query(dataset.id, filters=[RowFilter(columns[field], "eq", value)], filter_mode="and",
                                search=None, search_columns=[], sorts=[], limit=1, offset=0)
        return found[0].id if found else None

    def delete(self, uid: str, dataset_id: str, row_id: str, revision: int) -> dict:
        dataset = self.datasets.editable_definition(uid, dataset_id, None)
        self.rows.delete(uid, dataset, row_id, revision)
        self.datasets.notify_changed(dataset.id)
        self.datasets.audit.record(uid, "dataset.row_delete", "dataset", dataset.id, row_id=row_id)
        return {"ok": True}
