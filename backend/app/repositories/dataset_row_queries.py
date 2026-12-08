"""Dataset row filtering, projection, aggregation, and query execution helpers."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import and_, cast, func, literal, or_, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import joinedload

from ..core.dataset_types import (
    MAX_AGGREGATE_GROUPS, MAX_DATASET_ROWS, SYSTEM_TIME_KINDS, TEXT_FOLD_FUNCTION,
    CellValue, DatasetValue, dataset_timestamp, key_digest, timestamp_millis, write_fingerprint,
)
from ..models.dataset import Dataset, DatasetColumn, DatasetRelationEdge, DatasetRow, DatasetRowKey
from .datasets import DatasetRepository

FOLD_COLLATIONS = ("und-x-icu", "pg_c_utf8")  # Unicode case mapping that does not depend on the server locale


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


def filtered_query(datasets: DatasetRepository, dataset_id: str, filters, filter_mode: str,
                   search: str | None, search_columns: list[DatasetColumn]):
    engine = datasets.db.engine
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


def relation_choices(datasets: DatasetRepository, uid: str, target: Dataset, display: DatasetColumn, *,
                     search: str | None, row_ids: list[str], limit: int, offset: int) -> list[tuple[str, str | None]]:
    query, texts = filtered_query(datasets, target.id, [], "and", search, [display])
    visible = select(Dataset.id).where(Dataset.id == target.id, datasets._visible(uid))
    label = _column_value(display)
    statement = query.with_only_columns(DatasetRow.id, label).where(DatasetRow.dataset_id.in_(visible))
    if row_ids:
        statement = statement.where(DatasetRow.id.in_(row_ids))
    statement = statement.order_by(texts.fold(label).asc().nulls_last(), DatasetRow.id).limit(limit).offset(offset)
    with datasets.db.session() as session:
        return [(row_id, value) for row_id, value in session.execute(statement)]


def summarize(datasets: DatasetRepository, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
              filter_mode: str, search: str | None, search_columns: list[DatasetColumn],
              summaries: list[tuple[DatasetColumn, str]], group_by: DatasetColumn | None = None,
              group_offset: int = 0, group_limit: int = MAX_AGGREGATE_GROUPS + 1) -> list[dict]:
    query, texts = filtered_query(datasets, dataset_id, filters, filter_mode, search, search_columns)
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
    with datasets.db.session() as session:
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


def query_page(datasets: DatasetRepository, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
               filter_mode: str, search: str | None, search_columns: list[DatasetColumn],
               sorts: list[tuple[DatasetColumn, bool]], limit: int, offset: int,
               include_total: bool = False, include_relations: bool = False) -> tuple[list[DatasetRow], int | None]:
    query, texts = filtered_query(datasets, dataset_id, filters, filter_mode, search, search_columns)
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
    with datasets.db.session() as session:
        rows = list(session.scalars(page).unique())
        total = None
        if include_total:
            matches = query.with_only_columns(DatasetRow.id).limit(MAX_DATASET_ROWS + 1)
            total = session.scalar(select(func.count()).select_from(matches.subquery()))
        return rows, total


def project_page(datasets: DatasetRepository, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
                 search: str | None, search_columns: list[DatasetColumn], columns: list[DatasetColumn],
                 limit: int, offset: int) -> list[dict[str, DatasetValue]]:
    """Select approved column values in SQL without row metadata or diagnostics."""
    query, _ = filtered_query(datasets, dataset_id, filters, "and", search, search_columns)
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
    with datasets.db.session() as session:
        return [
            {column.key: dataset_timestamp(value) if column.kind in stamps else value
             for column, value in zip(columns, row, strict=True)}
            for row in session.execute(statement)
        ]
