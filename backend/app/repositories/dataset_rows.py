from __future__ import annotations

from collections.abc import Callable, Iterator
from time import time
from uuid import uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from ..core.dataset_formula import materialize_formulas
from ..core.dataset_types import (
    MAX_AGGREGATE_GROUPS, MAX_DATASET_ROWS, MAX_ROW_BYTES, CellValue, DatasetValue, dataset_size, key_digest,
)
from ..core.errors import AppError
from ..models.dataset import Dataset, DatasetColumn, DatasetRelationEdge, DatasetRow, DatasetRowKey
from ..models.dataset_access import DatasetApiToken, DatasetWorkflowGrant
from ..models.dataset_receipt import DatasetWriteReceipt
from ..models.run import Run
from ..models.team import WorkflowTeamShare
from ..models.workflow import Workflow
from . import dataset_row_queries as queries
from . import dataset_row_writes as writes
from .dataset_row_queries import ConnectedWrite, RelationAccess, RowFilter, RowFilterGroup, WorkflowWrite
from .datasets import DatasetRepository
from .runs import StaleLease

__all__ = [
    "ConnectedWrite", "DatasetRowRepository", "RelationAccess", "RowFilter", "RowFilterGroup", "WorkflowWrite",
]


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
        return queries.relation_choices(
            self.datasets, uid, target, display, search=search, row_ids=row_ids, limit=limit, offset=offset,
        )

    def query(self, dataset_id: str, *, filters: list[RowFilter], filter_mode: str, search: str | None,
              search_columns: list[DatasetColumn], sorts: list[tuple[DatasetColumn, bool]],
              limit: int, offset: int, include_relations: bool = False) -> list[DatasetRow]:
        rows, _ = self.query_page(dataset_id, filters=filters, filter_mode=filter_mode, search=search,
                                  search_columns=search_columns, sorts=sorts, limit=limit, offset=offset,
                                  include_relations=include_relations)
        return rows

    def _filtered_query(self, dataset_id, filters, filter_mode, search, search_columns):
        return queries.filtered_query(self.datasets, dataset_id, filters, filter_mode, search, search_columns)

    def summarize(self, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
                  filter_mode: str, search: str | None, search_columns: list[DatasetColumn],
                  summaries: list[tuple[DatasetColumn, str]], group_by: DatasetColumn | None = None,
                  group_offset: int = 0, group_limit: int = MAX_AGGREGATE_GROUPS + 1) -> list[dict]:
        return queries.summarize(
            self.datasets, dataset_id, filters=filters, filter_mode=filter_mode, search=search,
            search_columns=search_columns, summaries=summaries, group_by=group_by,
            group_offset=group_offset, group_limit=group_limit,
        )

    def query_page(self, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup], filter_mode: str, search: str | None,
                   search_columns: list[DatasetColumn], sorts: list[tuple[DatasetColumn, bool]],
                   limit: int, offset: int, include_total: bool = False,
                   include_relations: bool = False) -> tuple[list[DatasetRow], int | None]:
        return queries.query_page(
            self.datasets, dataset_id, filters=filters, filter_mode=filter_mode, search=search,
            search_columns=search_columns, sorts=sorts, limit=limit, offset=offset,
            include_total=include_total, include_relations=include_relations,
        )

    def project_page(self, dataset_id: str, *, filters: list[RowFilter | RowFilterGroup],
                     search: str | None, search_columns: list[DatasetColumn], columns: list[DatasetColumn],
                     limit: int, offset: int) -> list[dict[str, DatasetValue]]:
        return queries.project_page(
            self.datasets, dataset_id, filters=filters, search=search,
            search_columns=search_columns, columns=columns, limit=limit, offset=offset,
        )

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
        """Insert or update one row under the writer lock."""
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
        return writes.batch_update(self, uid, dataset, updates, records, removals)

    @staticmethod
    def _keys(dataset: Dataset, row: DatasetRow) -> Iterator[DatasetRowKey]:
        return writes.row_keys(dataset, row)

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
        writes.assign_auto_numbers(self.datasets, session, dataset, records)

    @staticmethod
    def _missing_relation_targets(session: Session, targets: dict[DatasetColumn, set[str]]) -> dict[DatasetColumn, set[str]]:
        return writes.missing_relation_targets(session, targets)

    def missing_relation_targets(self, uid: str, dataset: Dataset,
                                 targets: dict[DatasetColumn, set[str]]) -> dict[DatasetColumn, set[str]]:
        with self.datasets.db.session() as session:
            self.datasets.lock_relations(session, uid, dataset, list(targets), revision=dataset.revision)
            return self._missing_relation_targets(session, targets)

    def import_rows(self, uid: str, dataset: Dataset, values: list[dict], *, create: bool) -> None:
        writes.import_rows(self, uid, dataset, values, create=create)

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
        writes.clear_keys(session, dataset_id, row_id)

    @staticmethod
    def _protected_rows(session: Session, dataset_id: str, row_ids) -> set[str]:
        return writes.protected_rows(session, dataset_id, row_ids)

    @staticmethod
    def _clear_outgoing_edges(session: Session, dataset_id: str, row_ids) -> None:
        writes.clear_outgoing_edges(session, dataset_id, row_ids)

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
