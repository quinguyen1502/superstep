"""Run the portable Dataset contract with a dataset-scoped deployment credential."""
from pydantic import ValidationError

from ..core.dataset_filters import filter_rules
from ..core.dataset_types import TEXT_KINDS
from ..core.errors import AppError
from ..engine.dataset_nodes import ACCESS, delete_target, valid
from ..repositories.dataset_rows import ConnectedWrite, RelationAccess
from ..schemas.dataset import DatasetAggregateQuery, DatasetConnectedInput, DatasetRowIn, DatasetGroupedRowQuery, DatasetRowUpsert
from .dataset_access import TOKEN_PREFIX, DatasetAccessService, can_read
from .dataset_rows import DatasetRowService, _active_columns
from .dataset_service import _relation_definition
from .pat_service import digest


class DatasetConnectedService:
    def __init__(self, access: DatasetAccessService, rows: DatasetRowService):
        self.access, self.rows = access, rows

    def execute(self, dataset_id: str, secret: str, request: DatasetConnectedInput) -> dict:
        operation, arguments, fields = request.operation, request.arguments, request.fields
        deleting = operation == "delete_row"
        dataset, token = self.access.token_dataset(
            secret, dataset_id, "read" if deleting else ACCESS[operation], deleting=deleting,
        )
        if not valid({"dataset_id": dataset_id, "operation": operation, "fields": fields, "arguments": arguments}):
            raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
        write = ACCESS[operation] == "write"
        if (write or deleting) != (request.operation_id is not None) or (request.relation_credentials and not write):
            raise AppError("DATASET_NODE_ARGUMENTS_INVALID")

        columns = _active_columns(dataset)
        expected = {column.key: column for column in request.columns}
        if len(expected) != len(request.columns):
            raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
        referenced = {*fields}
        if operation in {"find_rows", "aggregate_rows"}:
            referenced.update(rule["field"] for _, rule in filter_rules(arguments))
            referenced.update(rule["field"] for rule in arguments.get("sorts", []))
            if arguments.get("search"):
                referenced.update(column.key for column in columns.values() if column.kind in TEXT_KINDS)
        if write:
            referenced.update(arguments["values"])
        if deleting and "key" in arguments:
            referenced.add(arguments["key"])
        if absent := sorted(referenced - expected.keys()):
            raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", field=absent[0])
        for field, contract in expected.items():
            column = columns.get(field)
            if (column is None or column.kind != contract.kind or column.unique != contract.unique
                    or column.required != contract.required or column.default_value != contract.default
                    or set(column.options) != set(contract.options)
                    or column.formula != (contract.formula.model_dump() if contract.formula else None)
                    or _relation_definition(column) != (contract.relation.model_dump() if contract.relation else None)
                    or (column.validation_rules or {}) != (contract.validation_rules.model_dump(exclude_none=True) if contract.validation_rules else {})):
                raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", field=field)
        if write:
            for field in columns.keys() - expected.keys():
                column = columns[field]
                if column.required and column.default_value is None:
                    raise AppError("DATASET_BINDING_SCHEMA_MISMATCH", field=field)

        try:
            if operation == "aggregate_rows":
                query = DatasetAggregateQuery.model_validate(arguments)
            elif operation == "find_rows":
                query = DatasetGroupedRowQuery.model_validate({**arguments, "fields": fields})
            elif write:
                schema = DatasetRowUpsert if operation == "upsert_row" else DatasetRowIn
                payload = schema.model_validate(arguments).model_dump(exclude={"schema_revision"})
            elif deleting:
                target = delete_target(arguments)
        except ValidationError as exc:
            raise AppError("DATASET_NODE_ARGUMENTS_INVALID") from exc

        uid = token.issuer_id
        if deleting:
            row_id, key, value = target
            receipt = ConnectedWrite(token.id, token.token_hash, request.operation_id,
                                     {"operation": operation, "fields": fields, "row_id": row_id, "key": key, "value": value})
            return self.rows.delete_granted(
                uid, dataset_id, row_id=row_id, key=key, value=value, schema_revision=dataset.revision,
                fields=fields, connected=receipt,
            )
        if write:
            targets = {columns[field].relation_target_id for field in payload["values"]
                       if columns[field].kind == "relation"}
            hashes = {}
            for credential in request.relation_credentials:
                secret = credential.token.get_secret_value()
                if (credential.dataset_id not in targets or credential.dataset_id in hashes
                        or not secret.startswith(TOKEN_PREFIX) or not secret.isascii()):
                    raise AppError("DATASET_RELATION_TARGET_INVALID")
                hashes[credential.dataset_id] = digest(secret)
            receipt = ConnectedWrite(token.id, token.token_hash, request.operation_id,
                                     {"operation": operation, "fields": fields, "arguments": payload})
            try:
                return self.rows.save(uid, dataset_id, schema_revision=dataset.revision, fields=fields,
                                      connected=receipt, readable=can_read(token.permission),
                                      relation_access=RelationAccess(token_hashes=hashes), **payload)
            except AppError as exc:
                if exc.code in {"PERMISSION_DENIED", "DATASET_NOT_FOUND"}:
                    raise AppError("AUTH_TOKEN_INVALID") from exc
                raise
        if operation == "find_rows":
            result = self.rows.query(uid, dataset_id, schema_revision=dataset.revision, **query.model_dump())
        elif operation == "aggregate_rows":
            result = self.rows.aggregate(uid, dataset_id, schema_revision=dataset.revision, **query.model_dump())
        else:
            row_id = arguments["row_id"]
            if len(row_id) > 100:
                raise AppError("DATASET_NODE_ARGUMENTS_INVALID")
            result = self.rows.get(uid, dataset_id, row_id, fields=fields, schema_revision=dataset.revision)
        self.access.datasets.audit.record(uid, "dataset.connected_read", "dataset", dataset_id,
                                          credential_id=token.id, operation=operation)
        return result
