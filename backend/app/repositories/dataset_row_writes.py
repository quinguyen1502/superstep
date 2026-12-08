"""Bulk dataset row writes, CSV import persistence, unique key, and edge maintenance."""
from __future__ import annotations

from collections.abc import Iterator
from time import time
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.dataset_formula import materialize_formulas
from ..core.dataset_types import MAX_DATASET_ROWS, MAX_ROW_BYTES, dataset_size, key_digest
from ..core.errors import AppError
from ..models.dataset import Dataset, DatasetColumn, DatasetRelationEdge, DatasetRow, DatasetRowKey


def row_keys(dataset: Dataset, row: DatasetRow) -> Iterator[DatasetRowKey]:
    for column in dataset.columns:
        value = row.values.get(column.key)
        if column.unique and not column.archived and value is not None:
            yield DatasetRowKey(dataset_id=dataset.id, field=column.key, row_id=row.id, value_hash=key_digest(value))


def assign_auto_numbers(datasets, session: Session, dataset: Dataset, records: list[dict]) -> None:
    columns = [column.key for column in dataset.columns if column.kind == "auto_number" and not column.archived]
    if columns and records:
        first = datasets.reserve_auto_numbers(session, dataset.id, len(records))
        for value, record in enumerate(records, first):
            record.update(dict.fromkeys(columns, value))


def missing_relation_targets(session: Session, targets: dict[DatasetColumn, set[str]]) -> dict[DatasetColumn, set[str]]:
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


def clear_keys(session: Session, dataset_id: str, row_id: str) -> None:
    session.execute(delete(DatasetRowKey).where(DatasetRowKey.dataset_id == dataset_id, DatasetRowKey.row_id == row_id))


def protected_rows(session: Session, dataset_id: str, row_ids) -> set[str]:
    statement = select(DatasetRelationEdge.target_row_id).where(
        DatasetRelationEdge.target_dataset_id == dataset_id, DatasetRelationEdge.target_row_id.in_(row_ids),
    ).distinct()
    return set(session.scalars(statement))


def clear_outgoing_edges(session: Session, dataset_id: str, row_ids) -> None:
    session.execute(delete(DatasetRelationEdge).where(
        DatasetRelationEdge.source_dataset_id == dataset_id, DatasetRelationEdge.source_row_id.in_(row_ids),
    ))


def batch_update(repo, uid: str, dataset: Dataset, updates: dict, records: list[dict],
                 removals: dict[str, int]) -> tuple[list[dict], list[dict]]:
    def issue(row_id, field, code, **params):
        return {"id": row_id, "field": field, "error": AppError(code, **params).to_dict()}

    with repo.datasets.db.session() as session:
        repo.datasets.lock(session, uid, dataset.id, dataset.revision)
        formulas = dataset.compile_formulas()
        statement = select(DatasetRow).where(DatasetRow.dataset_id == dataset.id, DatasetRow.id.in_([*updates, *removals]))
        rows = {row.id: row for row in session.scalars(statement)}
        changed, issues = {}, []
        protected = repo._protected_rows(session, dataset.id, removals) if removals else set()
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
            repo._assign_auto_numbers(session, dataset, records)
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
            session.add_all(repo._keys(dataset, row))
            result.append({"id": row.id, "revision": row.revision, "previous": previous})
        if removals:
            repo._clear_outgoing_edges(session, dataset.id, removals)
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
        session.add_all(key for row in added_rows for key in repo._keys(dataset, row))
        repo._commit(session, dataset.id, changed=bool(result or added_rows or removals))
        return result, [{"id": row.id, "revision": row.revision} for row in added_rows]


def import_rows(repo, uid: str, dataset: Dataset, values: list[dict], *, create: bool) -> None:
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
    with repo.datasets.db.session() as session:
        if create:
            if relation_columns:
                raise AppError("DATASET_CSV_MAPPING_INVALID")
            session.add(dataset)
            try:
                session.flush()
            except IntegrityError as exc:
                repo.datasets.raise_integrity_error(exc)
        if targets:
            repo.datasets.lock_relations(session, uid, dataset, list(targets), revision=dataset.revision)
            if repo._missing_relation_targets(session, targets):
                raise AppError("DATASET_RELATION_TARGET_INVALID")
        else:
            repo.datasets.lock(session, uid, dataset.id, dataset.revision)
        count = session.scalar(select(func.count()).select_from(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
        if count + len(values) > MAX_DATASET_ROWS:
            raise AppError("DATASET_ROW_LIMIT", max=MAX_DATASET_ROWS)
        repo._assign_auto_numbers(session, dataset, values)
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
        session.add_all(key for row in rows for key in repo._keys(dataset, row))
        if targets:
            session.add_all(
                DatasetRelationEdge(source_dataset_id=dataset.id, source_row_id=row.id, field=field,
                                    target_dataset_id=relation_columns[field].relation_target_id, target_row_id=target)
                for row, links in zip(rows, relations, strict=True) for field, target in links.items()
            )
        repo._commit(session, dataset.id, changed=bool(values) and not create)
