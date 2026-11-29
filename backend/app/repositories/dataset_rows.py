from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from time import time
from uuid import uuid4

from sqlalchemy import cast, and_, delete, func, literal, or_, select, text, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from ..core.dataset_formula import materialize_formulas
from ..core.dataset_types import MAX_AGGREGATE_GROUPS, MAX_DATASET_ROWS, SYSTEM_TIME_KINDS, TEXT_FOLD_FUNCTION, MAX_ROW_BYTES, CellValue, DatasetValue, dataset_size, dataset_timestamp, key_digest, timestamp_millis, write_fingerprint
from ..core.errors import AppError
from ..models.dataset import Dataset, DatasetColumn, DatasetRelationEdge, DatasetRow, DatasetRowKey
from ..models.dataset_access import DatasetApiToken, DatasetWorkflowGrant
from ..models.dataset_receipt import DatasetWriteReceipt
from ..models.run import Run
from ..models.team import WorkflowTeamShare
from ..models.workflow import Workflow
from .datasets import DatasetRepository
from .runs import StaleLease

@dataclass(frozen=True)
class WorkflowWrite:
    run_id: str
    workflow_id: str
    operation_id: str
    arguments: dict
    fence: int | None = None
    run_workflow_id: str | None = None
    actor_id: str | None = None

    @property
    def fingerprint(self) -> str:
        return write_fingerprint([self.workflow_id, self.arguments])

    @property
    def scope(self) -> str:
        return f"run:{self.run_id}"


@dataclass(frozen=True)
class ConnectedWrite:
    token_id: str
    token_hash: str
    operation_id: str
    arguments: dict

    @property
    def fingerprint(self) -> str:
        return write_fingerprint(self.arguments)

    @property
    def scope(self) -> str:
        return f"token:{self.token_id}"


@dataclass(frozen=True)
class RelationAccess:
    workflow_id: str | None = None
    token_hashes: dict[str, str] | None = None


@dataclass(frozen=True)
class RowFilter:
    column: DatasetColumn
    op: str
    value: CellValue | list[CellValue]


@dataclass(frozen=True)
class RowFilterGroup:
    conjunction: str
    children: list[RowFilter | RowFilterGroup]


def _column_value(column: DatasetColumn):
    if column.kind == "relation":
        return select(DatasetRelationEdge.target_row_id).where(
            DatasetRelationEdge.source_dataset_id == DatasetRow.dataset_id,
            DatasetRelationEdge.source_row_id == DatasetRow.id, DatasetRelationEdge.field == column.key,
        ).correlate(DatasetRow).scalar_subquery()
    if column.kind in SYSTEM_TIME_KINDS:
        stamp = DatasetRow.created if column.kind == "created_time" else DatasetRow.updated
        return func.floor(stamp * 1000)
    value = DatasetRow.values[column.key]
    if column.kind == "auto_number":
        return value.as_integer()
    if column.kind == "number":
        return value.as_float()
    if column.kind == "boolean":
        return value.as_boolean()
    return value.as_string()


FOLD_COLLATIONS = ("und-x-icu", "pg_c_utf8")  # Unicode case mapping that does not depend on the server locale


def _fold_collation(engine) -> str | None:
    """The PostgreSQL collation `lower` folds with: ICU or the builtin UTF-8 provider when present, else the database default."""
    if not hasattr(engine, "_dataset_fold_collation"):
        with engine.connect() as connection:
            names = set(connection.execute(
                text("SELECT collname FROM pg_collation WHERE collname = ANY(:names)"), {"names": list(FOLD_COLLATIONS)},
            ).scalars())
        engine._dataset_fold_collation = next((name for name in FOLD_COLLATIONS if name in names), None)
    return engine._dataset_fold_collation


@dataclass(frozen=True)
class _Text:
    """Dialect-specific text expressions: exact comparison and one Unicode case fold for both databases."""
    postgres: bool
    collation: str | None = None

    def exact(self, expression):
        return expression.collate("C" if self.postgres else "BINARY")

    def fold(self, expression):
        if not self.postgres:
            return getattr(func, TEXT_FOLD_FUNCTION)(expression)
        folded = func.lower(expression.collate(self.collation) if self.collation else expression)
        return folded.collate("C")

    def contains(self, expression, value: str):
        position = func.strpos if self.postgres else func.instr
        return position(self.fold(expression), self.fold(literal(value))) > 0


def _predicate(spec: RowFilter | RowFilterGroup, dataset_id: str, texts: _Text):
    if isinstance(spec, RowFilterGroup):
        combine = or_ if spec.conjunction == "or" else and_
        return combine(*(_predicate(child, dataset_id, texts) for child in spec.children))
    column, op, value = spec.column, spec.op, spec.value
    if column.kind == "relation":
        matching_edge = select(1).where(
            DatasetRelationEdge.source_dataset_id == dataset_id,
            DatasetRelationEdge.source_row_id == DatasetRow.id,
            DatasetRelationEdge.field == column.key,
        ).correlate(DatasetRow)
        if op in {"eq", "ne"}:
            matching_edge = matching_edge.where(texts.exact(DatasetRelationEdge.target_row_id) == value)
        reference = matching_edge.exists()
        return reference if op in {"eq", "not_null"} else ~reference
    expression = _column_value(column)
    if op in {"eq", "in"} and column.unique:
        hashes = [key_digest(item) for item in value] if op == "in" else [key_digest(value)]
        ids = select(DatasetRowKey.row_id).where(
            DatasetRowKey.dataset_id == dataset_id, DatasetRowKey.field == column.key,
            DatasetRowKey.value_hash.in_(hashes),
        )
        return DatasetRow.id.in_(ids)
    if column.kind == "multi_select":
        data = DatasetRow.values[column.key]
        if op == "is_null":
            return data.as_string().is_(None)
        if texts.postgres:
            matches = [cast(data, JSONB).contains([item]) for item in value]
        else:
            members = func.json_each(data).table_valued("value", joins_implicitly=True)
            matches = [select(1).select_from(members).where(members.c.value == item).exists() for item in value]
        combine = and_ if op == "contains_all" else or_
        return combine(*matches)
    if op in {"contains", "not_contains"}:
        contains = texts.contains(expression, value)
        return contains if op == "contains" else or_(expression.is_(None), ~contains)
    if op in {"is_null", "not_null"}:
        return expression.is_(None) if op == "is_null" else expression.is_not(None)
    if column.kind in SYSTEM_TIME_KINDS:
        value = [timestamp_millis(item) for item in value] if op in {"in", "not_in"} else timestamp_millis(value)
    elif column.kind not in {"number", "boolean", "auto_number"}:
        expression = texts.exact(expression)
    if op in {"in", "not_in"}:
        return expression.in_(value) if op == "in" else or_(expression.is_(None), expression.not_in(value))
    if op == "ne":
        return expression.is_distinct_from(value)
    return {
        "eq": expression.__eq__, "lt": expression.__lt__,
        "lte": expression.__le__, "gt": expression.__gt__, "gte": expression.__ge__,
    }[op](value)


def _summary_expression(column, operation, texts, matched):
    value = _column_value(column)
    if column.kind not in {"number", "boolean", "auto_number"} | SYSTEM_TIME_KINDS:
        value = texts.exact(value)
    filled = func.count(value)
    return {
        "count": filled,
        "empty_count": matched - filled,
        "empty_percent": 100.0 * (matched - filled) / func.nullif(matched, 0),
        "unique_count": func.count(value.distinct()),
        "sum": func.sum(value),
        "avg": func.avg(value),
        "min": func.min(value),
        "max": func.max(value),
    }[operation]


class DatasetRowRepository:
    def __init__(self, datasets: DatasetRepository):
        self.datasets = datasets

    def expire_receipts(self, cutoff: float) -> int:
        with self.datasets.db.session() as session:
            removed = session.execute(delete(DatasetWriteReceipt).where(DatasetWriteReceipt.created < cutoff))
            session.commit()
            return removed.rowcount

    def get(self, dataset_id: str, row_id: str, *, include_relations: bool = False) -> DatasetRow | None:
        options = (joinedload(DatasetRow.relation_edges),) if include_relations else ()
        with self.datasets.db.session() as session:
            return session.get(DatasetRow, (dataset_id, row_id), options=options)

    def relation_choices(self, uid: str, target: Dataset, display: DatasetColumn, *, search: str | None,
                         row_ids: list[str], limit: int, offset: int) -> list[tuple[str, str | None]]:
        query, texts = self._filtered_query(target.id, [], "and", search, [display])
        visible = select(Dataset.id).where(Dataset.id == target.id, self.datasets._visible(uid))
        label = _column_value(display)
        statement = query.with_only_columns(DatasetRow.id, label).where(DatasetRow.dataset_id.in_(visible))
        if row_ids:
            statement = statement.where(DatasetRow.id.in_(row_ids))
        statement = statement.order_by(texts.fold(label).asc().nulls_last(), DatasetRow.id).limit(limit).offset(offset)
        with self.datasets.db.session() as session:
            return [(row_id, value) for row_id, value in session.execute(statement)]

    def query(self, dataset_id: str, *, filters: list[RowFilter], filter_mode: str, search: str | None,
              search_columns: list[DatasetColumn], sorts: list[tuple[DatasetColumn, bool]],
              limit: int, offset: int, include_relations: bool = False) -> list[DatasetRow]:
        rows, _ = self.query_page(dataset_id, filters=filters, filter_mode=filter_mode, search=search,
                                  search_columns=search_columns, sorts=sorts, limit=limit, offset=offset,
                                  include_relations=include_relations)
        return rows

    def _filtered_query(self, dataset_id, filters, filter_mode, search, search_columns):
        engine = self.datasets.db.engine
        postgres = engine.dialect.name == "postgresql"
        texts = _Text(postgres, _fold_collation(engine) if postgres else None)
        query = select(DatasetRow).where(DatasetRow.dataset_id == dataset_id)
        if filters:
            combine = or_ if filter_mode == "or" else and_
            query = query.where(combine(*(_predicate(spec, dataset_id, texts) for spec in filters)))
        if search:
            matches = [texts.contains(_column_value(column), search) for column in search_columns]
            query = query.where(or_(*matches) if matches else literal(False))
        return query, texts

    def summarize(self, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
                  filter_mode: str, search: str | None, search_columns: list[DatasetColumn],
                  summaries: list[tuple[DatasetColumn, str]], group_by: DatasetColumn | None = None,
                  group_offset: int = 0, group_limit: int = MAX_AGGREGATE_GROUPS + 1) -> list[dict]:
        query, texts = self._filtered_query(dataset_id, filters, filter_mode, search, search_columns)
        matched = func.count()
        metrics = [_summary_expression(column, operation, texts, matched) for column, operation in summaries]
        if group_by is None:
            statement = query.with_only_columns(literal(None), matched, *metrics)
        else:
            key = _column_value(group_by)
            if group_by.kind not in {"number", "boolean", "auto_number"} | SYSTEM_TIME_KINDS:
                key = texts.exact(key)
            statement = query.with_only_columns(key, matched, *metrics).group_by(key)
            statement = statement.order_by(matched.desc(), key.asc().nulls_last()).limit(group_limit).offset(group_offset)
        with self.datasets.db.session() as session:
            groups = session.execute(statement).all()
        return [
            {"group": dataset_timestamp(key / 1000) if key is not None and group_by.kind in SYSTEM_TIME_KINDS else key,
             "total": total, "values": {
                column.key: dataset_timestamp(value / 1000)
                if value is not None and column.kind in SYSTEM_TIME_KINDS and operation in {"min", "max"} else value
                for (column, operation), value in zip(summaries, values, strict=True)
            }}
            for key, total, *values in groups
        ]

    def query_page(self, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup], filter_mode: str, search: str | None,
                   search_columns: list[DatasetColumn], sorts: list[tuple[DatasetColumn, bool]],
                   limit: int, offset: int, include_total: bool = False,
                   include_relations: bool = False) -> tuple[list[DatasetRow], int | None]:
        query, texts = self._filtered_query(dataset_id, filters, filter_mode, search, search_columns)
        order = []
        for sort, descending in sorts:
            expression = _column_value(sort)
            keys = [expression]
            if sort.kind not in {"number", "boolean", "auto_number"} | SYSTEM_TIME_KINDS:
                keys = [texts.fold(expression), texts.exact(expression)]  # case-insensitive, then exact as the tiebreak
            order.extend((key.desc() if descending else key.asc()).nulls_last() for key in keys)
        page = query.order_by(*(order or [DatasetRow.created]), DatasetRow.id).limit(limit).offset(offset)
        if include_relations:
            page = page.options(joinedload(DatasetRow.relation_edges))
        with self.datasets.db.session() as session:
            rows = list(session.scalars(page).unique())
            total = None
            if include_total:
                matches = query.with_only_columns(DatasetRow.id).limit(MAX_DATASET_ROWS + 1)
                total = session.scalar(select(func.count()).select_from(matches.subquery()))
            return rows, total

    def project_page(self, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
                     search: str | None, search_columns: list[DatasetColumn], columns: list[DatasetColumn],
                     limit: int, offset: int) -> list[dict[str, DatasetValue]]:
        """Select the approved values in SQL. Row identity and diagnostics stay out of the result."""
        query, _ = self._filtered_query(dataset_id, filters, "and", search, search_columns)
        stamps = {"created_time": DatasetRow.created, "updated_time": DatasetRow.updated}
        expressions = [
            stamps[column.kind] if column.kind in stamps
            else DatasetRow.values[column.key] if column.kind == "multi_select"
            else _column_value(column)
            for column in columns
        ]
        statement = (
            query.with_only_columns(*expressions).order_by(DatasetRow.created, DatasetRow.id)
            .limit(limit).offset(offset)
        )
        with self.datasets.db.session() as session:
            return [
                {column.key: dataset_timestamp(value) if column.kind in stamps else value
                 for column, value in zip(columns, row, strict=True)}
                for row in session.execute(statement)
            ]

    @staticmethod
    def _check_revision(row: DatasetRow, revision: int | None) -> None:
        if revision is not None and row.revision != revision:
            raise AppError("DATASET_ROW_CONFLICT")

    def _commit(self, session: Session, dataset_id: str, *, changed: bool) -> None:
        try:
            if changed:
                self.datasets.advance_data_revision(session, dataset_id)
            self.datasets._commit(session)
        except IntegrityError as exc:
            constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if constraint == "uq_dataset_write_identity" or "UNIQUE constraint failed: dataset_write_receipts.scope" in str(exc.orig):
                raise AppError("DATASET_RECEIPT_CONFLICT") from exc
            if constraint == "dataset_row_keys_pkey" or "UNIQUE constraint failed: dataset_row_keys." in str(exc.orig):
                raise AppError("DATASET_UNIQUE_CONFLICT") from exc
            raise

    @staticmethod
    def _set_relation_edge(session: Session, row: DatasetRow, column: DatasetColumn, target_row_id: str | None) -> bool:
        edge = session.get(DatasetRelationEdge, (row.dataset_id, row.id, column.key))
        if (edge.target_row_id if edge else None) == target_row_id:
            return False
        if target_row_id is None:
            session.delete(edge)
        elif edge is None:
            session.add(DatasetRelationEdge(source_dataset_id=row.dataset_id, source_row_id=row.id, field=column.key,
                                            target_dataset_id=column.relation_target_id, target_row_id=target_row_id))
        else:
            edge.target_row_id = target_row_id
        return True

    def _lock_relation_write(self, session: Session, uid: str, dataset: Dataset, columns: list[DatasetColumn],
                             access: RelationAccess | None) -> None:
        self.datasets.lock_relations(session, uid, dataset, columns, revision=dataset.revision)
        if access is None:
            raise AppError("DATASET_GRANT_DENIED")
        targets = sorted({column.relation_target_id for column in columns})
        if access.workflow_id is not None:
            workflow = session.get(Workflow, access.workflow_id, with_for_update={"read": True})
            if workflow is None or workflow.owner != uid:
                raise AppError("DATASET_GRANT_DENIED")
            if dataset.team_id is not None and session.get(
                WorkflowTeamShare, (workflow.id, dataset.team_id), with_for_update={"read": True},
            ) is None:
                raise AppError("DATASET_GRANT_DENIED")
            for target in targets:
                grant = session.get(DatasetWorkflowGrant, (target, workflow.id))
                if grant is None or grant.permission not in {"read", "read_write"}:
                    raise AppError("DATASET_GRANT_DENIED")
            return
        hashes = access.token_hashes or {}
        for target in targets:
            token = session.scalar(select(DatasetApiToken).where(
                DatasetApiToken.dataset_id == target, DatasetApiToken.token_hash == hashes.get(target),
                DatasetApiToken.revoked.is_(None), DatasetApiToken.permission.in_(("read", "read_write")),
            ))
            if token is None:
                raise AppError("DATASET_RELATION_TARGET_INVALID")
            target_dataset = session.get(Dataset, target)
            if target_dataset.owner_id is not None and target_dataset.owner_id != token.issuer_id:
                raise AppError("DATASET_RELATION_TARGET_INVALID")
            try:
                self.datasets.require_relation_actor(session, token.issuer_id, target_dataset)
            except AppError as exc:
                raise AppError("DATASET_RELATION_TARGET_INVALID") from exc

    @staticmethod
    def _require_relation_target(session: Session, column: DatasetColumn, target_row_id: str | None) -> None:
        if target_row_id is not None and session.get(DatasetRow, (column.relation_target_id, target_row_id)) is None:
            raise AppError("DATASET_RELATION_TARGET_INVALID")

    def validate_relation_write(self, uid: str, dataset: Dataset, relations: dict[DatasetColumn, str | None],
                                access: RelationAccess) -> None:
        with self.datasets.db.session() as session:
            self._lock_relation_write(session, uid, dataset, list(relations), access)
            for column, target_row_id in relations.items():
                self._require_relation_target(session, column, target_row_id)

    def set_relation(self, uid: str, dataset: Dataset, row_id: str, column: DatasetColumn,
                     revision: int, target_row_id: str | None) -> tuple[DatasetRow, bool]:
        with self.datasets.db.session() as session:
            self.datasets.lock_relations(session, uid, dataset, [column] if target_row_id else [],
                                         revision=dataset.revision)
            row = session.get(DatasetRow, (dataset.id, row_id))
            if row is None:
                raise AppError("DATASET_ROW_NOT_FOUND")
            self._check_revision(row, revision)
            self._require_relation_target(session, column, target_row_id)
            if not self._set_relation_edge(session, row, column, target_row_id):
                return row, False
            row.updated, row.revision = time(), row.revision + 1
            self._commit(session, dataset.id, changed=True)
            return row, True

    def save(self, uid: str, dataset: Dataset, build_values: Callable[[dict | None], dict], *,
             row_id: str | None = None, revision: int | None = None,
             match: tuple[str, CellValue] | None = None, workflow: WorkflowWrite | None = None,
             connected: ConnectedWrite | None = None, reveal: bool = False,
             include_relations: bool = False, relations: dict[DatasetColumn, str | None] | None = None,
             relation_access: RelationAccess | None = None) -> tuple[DatasetRow, bool, bool, bool]:
        """Insert or update one row under the writer lock.

        Returns the row, whether it was inserted, whether a receipt was replayed, and whether stored values
        changed. `reveal` means the caller will see cell values; it is re-checked against the locked grant or
        token so a concurrent downgrade to write-only fails closed.
        """
        receipt = workflow or connected
        relations = relations or {}
        options = (joinedload(DatasetRow.relation_edges),) if include_relations else ()
        with self.datasets.db.session() as session:
            if workflow and workflow.fence is not None:
                checked = session.execute(update(Run).where(
                    Run.id == workflow.run_id, Run.workflow_id == (workflow.run_workflow_id or workflow.workflow_id),
                    Run.lease_gen == workflow.fence,
                ).values(lease_gen=Run.lease_gen))
                if checked.rowcount != 1:
                    raise StaleLease(workflow.run_id)
            if relations:
                self._lock_relation_write(session, uid, dataset, list(relations), relation_access)
            else:
                self.datasets.lock(session, uid, dataset.id, dataset.revision)
            if workflow:
                grant = session.get(DatasetWorkflowGrant, (dataset.id, workflow.workflow_id))
                if grant is None or grant.permission not in {"write", "read_write"}:
                    raise AppError("DATASET_GRANT_DENIED")
                if reveal and grant.permission != "read_write":
                    raise AppError("DATASET_GRANT_DENIED")
            if connected:
                token = session.get(DatasetApiToken, connected.token_id)
                if (token is None or token.dataset_id != dataset.id or token.issuer_id != uid
                        or token.token_hash != connected.token_hash or token.revoked is not None):
                    raise AppError("AUTH_TOKEN_INVALID")
                if token.permission not in {"write", "read_write"}:
                    raise AppError("DATASET_TOKEN_SCOPE")
                if reveal and token.permission != "read_write":
                    raise AppError("DATASET_GRANT_DENIED")
            if receipt:
                fingerprint = receipt.fingerprint
                scope = receipt.scope
                previous = session.scalar(select(DatasetWriteReceipt).where(
                    DatasetWriteReceipt.scope == scope, DatasetWriteReceipt.operation_id == receipt.operation_id,
                ))
                if previous is not None:
                    if previous.dataset_id != dataset.id or previous.fingerprint != fingerprint:
                        raise AppError("DATASET_RECEIPT_CONFLICT")
                    result = previous.result
                    row = session.get(DatasetRow, (dataset.id, result["row_id"]), options=options)
                    if row is None:
                        row = DatasetRow(dataset_id=dataset.id, id=result["row_id"], revision=result["revision"])
                    return row, result["inserted"], True, False
            for column, target_row_id in relations.items():
                self._require_relation_target(session, column, target_row_id)
            if match is not None:
                field, value = match
                key = session.get(DatasetRowKey, (dataset.id, field, key_digest(value)))
                row_id = key.row_id if key is not None else None
            row = session.get(DatasetRow, (dataset.id, row_id), options=options) if row_id is not None else None
            if row is None and row_id is not None:
                raise AppError("DATASET_ROW_NOT_FOUND")
            values = build_values(row.values if row is not None else None)
            now = time()
            inserted = row is None
            if inserted:
                count = session.scalar(select(func.count()).select_from(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
                if count >= MAX_DATASET_ROWS:
                    raise AppError("DATASET_ROW_LIMIT", max=MAX_DATASET_ROWS)
                self._assign_auto_numbers(session, dataset, [values])
            else:
                self._check_revision(row, revision)
            values, errors = materialize_formulas(dataset.compile_formulas(), values)
            if dataset_size(values) > MAX_ROW_BYTES:
                raise AppError("DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES)
            values_changed = inserted or values != row.values or errors != row.formula_errors
            if inserted:
                row = DatasetRow(dataset_id=dataset.id, id=uuid4().hex, values=values, formula_errors=errors,
                                 revision=1, created=now, updated=now, relation_edges=[])
                session.add(row)
                session.flush()
            elif values_changed:
                row.values, row.formula_errors = values, errors
                self._clear_keys(session, dataset.id, row.id)
            relation_changed = False
            for column, target_row_id in relations.items():
                if self._set_relation_edge(session, row, column, target_row_id):
                    relation_changed = True
            changed = values_changed or relation_changed
            if changed and not inserted:
                row.updated, row.revision = now, row.revision + 1
            if values_changed:
                session.add_all(self._keys(dataset, row))
            if relation_changed and include_relations:
                session.flush()
                session.refresh(row, ["relation_edges"])
            if receipt:
                result = {"row_id": row.id, "inserted": inserted, "revision": row.revision}
                session.add(DatasetWriteReceipt(dataset_id=dataset.id, scope=scope, operation_id=receipt.operation_id,
                                                fingerprint=fingerprint, result=result, created=now))
            self._commit(session, dataset.id, changed=changed)
            return row, inserted, False, changed

    def batch_update(self, uid: str, dataset: Dataset, updates: dict, records: list[dict],
                     removals: dict[str, int]) -> tuple[list[dict], list[dict]]:
        def issue(row_id, field, code, **params):
            return {"id": row_id, "field": field, "error": AppError(code, **params).to_dict()}

        with self.datasets.db.session() as session:
            self.datasets.lock(session, uid, dataset.id, dataset.revision)
            formulas = dataset.compile_formulas()
            statement = select(DatasetRow).where(DatasetRow.dataset_id == dataset.id, DatasetRow.id.in_([*updates, *removals]))
            rows = {row.id: row for row in session.scalars(statement)}
            changed, issues = {}, []
            protected = self._protected_rows(session, dataset.id, removals) if removals else set()
            for row_id, revision in removals.items():
                row = rows.get(row_id)
                if row is None or row.revision != revision:
                    issues.append(issue(row_id, None, "DATASET_ROW_NOT_FOUND" if row is None else "DATASET_ROW_CONFLICT"))
                elif row_id in protected:
                    issues.append(issue(row_id, None, "DATASET_RELATION_REFERENCED"))
            computed_records = []
            if records:
                total = session.scalar(select(func.count()).select_from(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
                if total + len(records) > MAX_DATASET_ROWS:
                    raise AppError("DATASET_ROW_LIMIT", max=MAX_DATASET_ROWS)
                self._assign_auto_numbers(session, dataset, records)
                computed_records = [materialize_formulas(formulas, record) for record in records]
                for index, (record, _) in enumerate(computed_records, 1):
                    if dataset_size(record) > MAX_ROW_BYTES:
                        issues.append({"index": index, "field": None, "error": AppError("DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES).to_dict()})
            for row_id, (revision, cells) in updates.items():
                row = rows.get(row_id)
                row_error = "DATASET_ROW_NOT_FOUND" if row is None else "DATASET_ROW_CONFLICT" if row.revision != revision else None
                if row_error:
                    issues.extend(issue(row_id, field, row_error) for field in cells)
                    continue
                previous = {field: row.values.get(field) for field, value in cells.items() if row.values.get(field) != value}
                if not previous:
                    continue
                next_values, errors = materialize_formulas(formulas, {**row.values, **cells})
                if dataset_size(next_values) > MAX_ROW_BYTES:
                    issues.extend(issue(row_id, field, "DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES) for field in previous)
                    continue
                changed[row_id] = (row, previous, next_values, errors)
            if issues:
                raise AppError("DATASET_BATCH_CONFLICT", details={"issues": issues})

            keys = {}
            unique = {column.key for column in dataset.columns if column.unique and not column.archived}
            for row_id, (_, previous, values, _) in changed.items():
                for field in previous.keys() & unique:
                    value = values[field]
                    if value is None:
                        continue
                    identity = (field, key_digest(value))
                    if identity in keys:
                        issues.append(issue(row_id, field, "DATASET_UNIQUE_CONFLICT"))
                        issues.append(issue(keys[identity], field, "DATASET_UNIQUE_CONFLICT"))
                    keys[identity] = row_id
            added = []
            for index, (record, errors) in enumerate(computed_records, 1):
                row_id = uuid4().hex
                for field in unique:
                    value = record.get(field)
                    if value is None:
                        continue
                    identity = (field, key_digest(value))
                    if identity in keys:
                        issues.append({"index": index, "field": field, "error": AppError("DATASET_UNIQUE_CONFLICT").to_dict()})
                    keys[identity] = row_id
                added.append((row_id, record, errors))
            added_indices = {row_id: index for index, (row_id, _, _) in enumerate(added, 1)}
            for (field, digest), row_id in keys.items():
                existing = session.get(DatasetRowKey, (dataset.id, field, digest))
                if existing is not None and existing.row_id not in removals and (
                    existing.row_id not in changed or field not in changed[existing.row_id][1]
                ):
                    conflict = issue(row_id, field, "DATASET_UNIQUE_CONFLICT")
                    if row_id in added_indices:
                        del conflict["id"]
                        conflict["index"] = added_indices[row_id]
                    issues.append(conflict)
            if issues:
                raise AppError("DATASET_BATCH_CONFLICT", details={"issues": issues})

            if changed or removals:
                session.execute(delete(DatasetRowKey).where(
                    DatasetRowKey.dataset_id == dataset.id, DatasetRowKey.row_id.in_([*changed, *removals]),
                ))
            now = time()
            result = []
            for row, previous, values, errors in changed.values():
                row.values, row.formula_errors = values, errors
                row.updated, row.revision = now, row.revision + 1
                session.add_all(self._keys(dataset, row))
                result.append({"id": row.id, "revision": row.revision, "previous": previous})
            if removals:
                self._clear_outgoing_edges(session, dataset.id, removals)
            for row_id in removals:
                session.delete(rows[row_id])
            added_rows = []
            for index, (row_id, record, errors) in enumerate(added):
                timestamp = now + index / 1_000_000
                row = DatasetRow(dataset_id=dataset.id, id=row_id, values=record, formula_errors=errors,
                                 revision=1, created=timestamp, updated=timestamp)
                added_rows.append(row)
            session.add_all(added_rows)
            session.flush()
            session.add_all(key for row in added_rows for key in self._keys(dataset, row))
            self._commit(session, dataset.id, changed=bool(result or added_rows or removals))
            return result, [{"id": row.id, "revision": row.revision} for row in added_rows]

    @staticmethod
    def _keys(dataset: Dataset, row: DatasetRow) -> Iterator[DatasetRowKey]:
        for column in dataset.columns:
            value = row.values.get(column.key)
            if column.unique and not column.archived and value is not None:
                yield DatasetRowKey(dataset_id=dataset.id, field=column.key, row_id=row.id, value_hash=key_digest(value))

    def matching_keys(self, dataset_id: str, field: str, hashes: set[str]) -> set[str]:
        candidates = sorted(hashes)
        found: set[str] = set()
        with self.datasets.db.session() as session:
            for start in range(0, len(candidates), 200):
                found.update(session.scalars(select(DatasetRowKey.value_hash).where(
                    DatasetRowKey.dataset_id == dataset_id, DatasetRowKey.field == field,
                    DatasetRowKey.value_hash.in_(candidates[start:start + 200]),
                )))
        return found

    def _assign_auto_numbers(self, session: Session, dataset: Dataset, records: list[dict]) -> None:
        columns = [column.key for column in dataset.columns if column.kind == "auto_number" and not column.archived]
        if columns and records:
            first = self.datasets.reserve_auto_numbers(session, dataset.id, len(records))
            for value, record in enumerate(records, first):
                record.update(dict.fromkeys(columns, value))

    @staticmethod
    def _missing_relation_targets(session: Session, targets: dict[DatasetColumn, set[str]]) -> dict[DatasetColumn, set[str]]:
        missing = {}
        for column, ids in targets.items():
            existing = set()
            ordered = sorted(ids)
            for offset in range(0, len(ordered), 400):
                existing.update(session.scalars(select(DatasetRow.id).where(
                    DatasetRow.dataset_id == column.relation_target_id, DatasetRow.id.in_(ordered[offset:offset + 400]),
                )))
            if absent := ids - existing:
                missing[column] = absent
        return missing

    def missing_relation_targets(self, uid: str, dataset: Dataset,
                                 targets: dict[DatasetColumn, set[str]]) -> dict[DatasetColumn, set[str]]:
        with self.datasets.db.session() as session:
            self.datasets.lock_relations(session, uid, dataset, list(targets), revision=dataset.revision)
            return self._missing_relation_targets(session, targets)

    def import_rows(self, uid: str, dataset: Dataset, values: list[dict], *, create: bool) -> None:
        relation_columns = {column.key: column for column in dataset.columns if column.kind == "relation" and not column.archived}
        targets: dict[DatasetColumn, set[str]] = {}
        relations: list[dict[str, str]] = []
        if relation_columns:
            for record in values:
                links = {field: record[field] for field in record.keys() & relation_columns.keys() if record[field] is not None}
                relations.append(links)
                for field, target in links.items():
                    targets.setdefault(relation_columns[field], set()).add(target)
            values = [{field: value for field, value in record.items() if field not in relation_columns} for record in values]
        with self.datasets.db.session() as session:
            if create:
                if relation_columns:
                    raise AppError("DATASET_CSV_MAPPING_INVALID")
                session.add(dataset)
                try:
                    session.flush()
                except IntegrityError as exc:
                    self.datasets.raise_integrity_error(exc)
            if targets:
                self.datasets.lock_relations(session, uid, dataset, list(targets), revision=dataset.revision)
                if self._missing_relation_targets(session, targets):
                    raise AppError("DATASET_RELATION_TARGET_INVALID")
            else:
                self.datasets.lock(session, uid, dataset.id, dataset.revision)
            count = session.scalar(select(func.count()).select_from(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
            if count + len(values) > MAX_DATASET_ROWS:
                raise AppError("DATASET_ROW_LIMIT", max=MAX_DATASET_ROWS)
            self._assign_auto_numbers(session, dataset, values)
            formulas = dataset.compile_formulas()
            now = time()
            rows = []
            for index, record in enumerate(values):
                computed_values, errors = materialize_formulas(formulas, record)
                if dataset_size(computed_values) > MAX_ROW_BYTES:
                    raise AppError("DATASET_ROW_TOO_LARGE", max=MAX_ROW_BYTES)
                timestamp = now + index / 1_000_000
                rows.append(DatasetRow(dataset_id=dataset.id, id=uuid4().hex, values=computed_values, formula_errors=errors,
                                       revision=1, created=timestamp, updated=timestamp))
            session.add_all(rows)
            session.flush()
            session.add_all(key for row in rows for key in self._keys(dataset, row))
            if targets:
                session.add_all(
                    DatasetRelationEdge(source_dataset_id=dataset.id, source_row_id=row.id, field=field,
                                        target_dataset_id=relation_columns[field].relation_target_id, target_row_id=target)
                    for row, links in zip(rows, relations, strict=True) for field, target in links.items()
                )
            self._commit(session, dataset.id, changed=bool(values) and not create)

    def export_rows(self, uid: str, dataset_id: str, *, include_relations: bool = False) -> Iterator[DatasetRow]:
        statement = select(DatasetRow).join(Dataset, DatasetRow.dataset_id == Dataset.id).where(
            DatasetRow.dataset_id == dataset_id, self.datasets._visible(uid),
        ).order_by(DatasetRow.created, DatasetRow.id).execution_options(yield_per=128)
        if include_relations:
            statement = statement.options(selectinload(DatasetRow.relation_edges))
        with self.datasets.db.session() as session:
            yield from session.scalars(statement)

    @staticmethod
    def _clear_keys(session: Session, dataset_id: str, row_id: str) -> None:
        session.execute(delete(DatasetRowKey).where(DatasetRowKey.dataset_id == dataset_id, DatasetRowKey.row_id == row_id))

    @staticmethod
    def _protected_rows(session: Session, dataset_id: str, row_ids) -> set[str]:
        statement = select(DatasetRelationEdge.target_row_id).where(
            DatasetRelationEdge.target_dataset_id == dataset_id, DatasetRelationEdge.target_row_id.in_(row_ids),
        ).distinct()
        return set(session.scalars(statement))

    @staticmethod
    def _clear_outgoing_edges(session: Session, dataset_id: str, row_ids) -> None:
        session.execute(delete(DatasetRelationEdge).where(
            DatasetRelationEdge.source_dataset_id == dataset_id, DatasetRelationEdge.source_row_id.in_(row_ids),
        ))

    def require_removable(self, dataset_id: str, row_id: str) -> None:
        with self.datasets.db.session() as session:
            if self._protected_rows(session, dataset_id, [row_id]):
                raise AppError("DATASET_RELATION_REFERENCED")

    def _delete_row(self, session: Session, row: DatasetRow) -> None:
        if self._protected_rows(session, row.dataset_id, [row.id]):
            raise AppError("DATASET_RELATION_REFERENCED")
        self._clear_outgoing_edges(session, row.dataset_id, [row.id])
        self._clear_keys(session, row.dataset_id, row.id)
        session.delete(row)

    def remove(self, uid: str, dataset: Dataset, *, row_id: str | None, match: tuple[str, CellValue] | None,
               workflow: WorkflowWrite | None = None, connected: ConnectedWrite | None = None) -> tuple[str, bool]:
        receipt = workflow or connected
        with self.datasets.db.session() as session:
            if workflow and workflow.fence is not None:
                checked = session.execute(update(Run).where(
                    Run.id == workflow.run_id, Run.workflow_id == (workflow.run_workflow_id or workflow.workflow_id),
                    Run.lease_gen == workflow.fence,
                ).values(lease_gen=Run.lease_gen))
                if checked.rowcount != 1:
                    raise StaleLease(workflow.run_id)
            self.datasets.lock(session, uid, dataset.id, dataset.revision)
            if workflow:
                grant = session.get(DatasetWorkflowGrant, (dataset.id, workflow.workflow_id))
                if grant is None or not grant.allow_delete:
                    raise AppError("DATASET_GRANT_DENIED")
            if connected:
                token = session.get(DatasetApiToken, connected.token_id)
                if (token is None or token.dataset_id != dataset.id or token.issuer_id != uid
                        or token.token_hash != connected.token_hash or token.revoked is not None):
                    raise AppError("AUTH_TOKEN_INVALID")
                if not token.allow_delete:
                    raise AppError("DATASET_TOKEN_SCOPE")
            if receipt:
                fingerprint, scope = receipt.fingerprint, receipt.scope
                previous = session.scalar(select(DatasetWriteReceipt).where(
                    DatasetWriteReceipt.scope == scope, DatasetWriteReceipt.operation_id == receipt.operation_id,
                ))
                if previous is not None:
                    if previous.dataset_id != dataset.id or previous.fingerprint != fingerprint:
                        raise AppError("DATASET_RECEIPT_CONFLICT")
                    return previous.result["row_id"], True
            if match is not None:
                field, value = match
                key = session.get(DatasetRowKey, (dataset.id, field, key_digest(value)))
                row_id = key.row_id if key is not None else None
            row = session.get(DatasetRow, (dataset.id, row_id)) if row_id is not None else None
            if row is None:
                raise AppError("DATASET_ROW_NOT_FOUND")
            deleted_id = row.id
            self._delete_row(session, row)
            if receipt:
                session.add(DatasetWriteReceipt(
                    dataset_id=dataset.id, scope=scope, operation_id=receipt.operation_id, fingerprint=fingerprint,
                    result={"row_id": deleted_id, "deleted": True}, created=time(),
                ))
            self._commit(session, dataset.id, changed=True)
            return deleted_id, False

    def delete(self, uid: str, dataset: Dataset, row_id: str, revision: int | None) -> None:
        with self.datasets.db.session() as session:
            self.datasets.lock(session, uid, dataset.id, dataset.revision)
            row = session.get(DatasetRow, (dataset.id, row_id))
            if row is None:
                raise AppError("DATASET_ROW_NOT_FOUND")
            self._check_revision(row, revision)
            self._delete_row(session, row)
            self._commit(session, dataset.id, changed=True)
