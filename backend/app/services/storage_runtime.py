"""Workflow grant management and trusted runtime reads/writes for private Storage files."""
from hashlib import sha256
from io import BytesIO
from time import time

from ..core import config, permissions as P
from ..core.errors import AppError
from ..engine import storage_files
from ..models import StorageCollection, StorageWorkflowGrant, Workflow
from ..storage.base import StoreError
from ..storage.library import object_key
from .storage_library import StorageService, file_meta

GRANT_PERMISSIONS = ("read", "write", "read_write")
MAX_WRITE_BYTES = 1024 * 1024


def _allows(granted: str, required: str) -> bool:
    if required == "read":
        return granted in {"read", "read_write"}
    if required == "write":
        return granted in {"write", "read_write"}
    return False


class StorageRuntimeService:
    def __init__(self, storage: StorageService, audit=None):
        self.storage = storage
        self.access = storage.access
        self.audit = audit

    def _in_scope(self, collection: StorageCollection, workflow: Workflow) -> bool:
        owner = workflow.owner
        if owner is None or self.access.role(owner) is None:
            return False
        if collection.team_id is None:
            return collection.owner_id == owner
        teams = self.access.teams
        return collection.team_id in teams.teams_of(owner) and any(
            share.team_id == collection.team_id for share, _ in teams.shares_for_workflow(workflow.id)
        )

    def list_access(self, uid: str, collection_id: str) -> dict:
        collection = self.storage._collection(uid, collection_id, write=True)
        seen: set[str] = set()
        workflows = []
        for workflow, _ in self.access.visible(uid):
            if workflow.id in seen:
                continue
            if self.access.may(workflow.id, uid, P.SHARE) and self._in_scope(collection, workflow):
                seen.add(workflow.id)
                workflows.append({"id": workflow.id, "name": workflow.name})
        return {
            "grants": [
                {
                    "workflow_id": grant.workflow_id,
                    "workflow_name": name,
                    "permission": grant.permission,
                    "created": grant.created,
                }
                for grant, name in self.storage.repo.grants(collection.id)
            ],
            "workflows": workflows,
        }

    def grant_status(self, uid: str, collection_id: str, workflow_id: str) -> dict:
        collection = self.storage._collection(uid, collection_id)
        workflow = self.access.workflow(workflow_id, uid, P.VIEW)
        in_scope = self._in_scope(collection, workflow)
        grant = self.storage.repo.grant(collection.id, workflow.id) if in_scope else None
        return {
            "granted": grant is not None,
            "permission": grant.permission if grant is not None else None,
            "in_scope": in_scope,
            "can_manage": self.access.can(uid, P.RESOURCES_MANAGE) and self.access.may(workflow.id, uid, P.SHARE),
        }

    def grant(self, uid: str, collection_id: str, workflow_id: str, permission: str = "read") -> dict:
        if permission not in GRANT_PERMISSIONS:
            raise AppError("BAD_REQUEST")
        collection = self.storage._collection(uid, collection_id, write=True)
        workflow = self.access.workflow(workflow_id, uid, P.SHARE)
        if not self._in_scope(collection, workflow):
            if collection.team_id is not None:
                team = self.access.teams.get(collection.team_id)
                raise AppError("STORAGE_WORKFLOW_NOT_SHARED", team=team.name if team else collection.team_id)
            raise AppError("STORAGE_GRANT_SCOPE_MISMATCH")
        row = StorageWorkflowGrant(
            collection_id=collection.id,
            workflow_id=workflow.id,
            permission=permission,
            created=time(),
        )
        if not self.storage.repo.set_grant(uid, collection.id, row):
            raise AppError("STORAGE_COLLECTION_NOT_FOUND")
        if self.audit is not None:
            self.audit.record(
                uid, "storage.grant", "storage_collection", collection.id,
                workflow_id=workflow.id, permission=permission,
            )
        return {"workflow_id": workflow.id, "workflow_name": workflow.name, "granted": True, "permission": permission}

    def revoke_grant(self, uid: str, collection_id: str, workflow_id: str) -> dict:
        collection = self.storage._collection(uid, collection_id, write=True)
        if not self.storage.repo.revoke_grant(uid, collection.id, workflow_id):
            raise AppError("STORAGE_COLLECTION_NOT_FOUND")
        if self.audit is not None:
            self.audit.record(uid, "storage.grant_revoke", "storage_collection", collection.id, workflow_id=workflow_id)
        return {"ok": True}

    def authorize_changes(self, actor: str, before: dict | None, workflow: dict) -> None:
        previous = storage_files.bindings(before)
        for key, binding in storage_files.bindings(workflow).items():
            if binding == previous.get(key):
                continue
            collection_id = binding.get("collection_id")
            if not isinstance(collection_id, str) or not collection_id.strip():
                continue
            cid = collection_id.strip()
            writes = (
                binding.get("operation") == "write_file"
                or (isinstance(binding.get("operations"), list) and "write_file" in binding["operations"])
            )
            self.storage._collection(actor, cid, write=writes)
            if binding.get("source") == "file":
                file_id = binding.get("file_id")
                if isinstance(file_id, str) and file_id.strip():
                    self.storage._file(actor, cid, file_id.strip())

    def _authorize_runtime(
        self,
        *,
        actor: str,
        workflow_id: str | None,
        source: str,
        demo: bool,
        collection_id: object,
        required: str,
    ) -> StorageCollection:
        self.storage.available()
        if demo or source not in {"ui", "test"}:
            raise AppError("STORAGE_TRIGGER_UNAVAILABLE")
        if not workflow_id or workflow_id == "adhoc":
            raise AppError("STORAGE_GRANT_DENIED")
        try:
            workflow = self.access.workflow(workflow_id, actor, P.RUN)
        except AppError as exc:
            raise AppError("STORAGE_GRANT_DENIED") from exc
        if not isinstance(collection_id, str) or not collection_id.strip():
            raise AppError("STORAGE_GRANT_DENIED")
        collection = self.storage.repo.collection(actor, collection_id.strip())
        if collection is None:
            raise AppError("STORAGE_GRANT_DENIED")
        grant = self.storage.repo.grant(collection.id, workflow.id)
        if grant is None or not self._in_scope(collection, workflow) or not _allows(grant.permission, required):
            raise AppError("STORAGE_GRANT_DENIED")
        if required == "write" and not self.access.can(actor, P.RESOURCES_MANAGE):
            raise AppError("STORAGE_GRANT_DENIED")
        return collection

    def _read_row_text(self, collection: StorageCollection, file_id: str) -> tuple:
        clean_id = file_id.strip() if isinstance(file_id, str) else ""
        row = self.storage.repo.file(collection.id, clean_id) if clean_id else None
        if row is None:
            raise AppError("STORAGE_FILE_NOT_FOUND")
        storage_files.check_supported_meta(row.name, row.content_type)
        max_bytes = min(config.storage_read_max_kb() * 1024, config.storage_max_file_mb() * 1024 * 1024)
        if row.size > max_bytes:
            raise AppError("STORAGE_FILE_TOO_LARGE", max_kb=max(1, max_bytes // 1024))
        try:
            chunks = self.storage._stored_backend(row).open(object_key(row.id))
            text = storage_files.decode_bounded_text(row.name, row.content_type, chunks, max_bytes)
        except StoreError as exc:
            code = "STORAGE_FILE_NOT_FOUND" if exc.missing else "STORAGE_BACKEND_UNAVAILABLE"
            raise AppError(code) from None
        return row, text

    def read(self, *, actor: str, workflow_id: str | None, source: str, demo: bool, binding: dict, file_id: str) -> dict:
        """Resolve and stream one bounded UTF-8 text file after checking actor, collection, and read grant."""
        cid = binding.get("collection_id") if isinstance(binding, dict) else None
        collection = self._authorize_runtime(
            actor=actor, workflow_id=workflow_id, source=source, demo=demo, collection_id=cid, required="read",
        )
        row, text = self._read_row_text(collection, file_id)
        return {"name": row.name, "content_type": row.content_type, "size": row.size, "text": text}

    def execute(
        self,
        *,
        actor: str,
        workflow_id: str | None,
        source: str,
        demo: bool,
        dry_run: bool,
        run_id: str,
        operation_id: str | None,
        binding: dict,
        arguments: dict,
    ) -> dict:
        """Execute a Storage node or Agent tool operation (`list_files`, `read_file`, `write_file`)."""
        if not isinstance(binding, dict) or not isinstance(arguments, dict):
            raise AppError("BAD_REQUEST")
        operation = binding.get("operation")
        required = "write" if operation == "write_file" else "read"
        collection = self._authorize_runtime(
            actor=actor,
            workflow_id=workflow_id,
            source=source,
            demo=demo,
            collection_id=binding.get("collection_id"),
            required=required,
        )
        if operation == "list_files":
            raw_limit = arguments.get("limit", 20)
            if isinstance(raw_limit, bool) or not isinstance(raw_limit, int):
                raise AppError("BAD_REQUEST")
            limit = max(1, min(50, raw_limit))
            query = str(arguments.get("query") or "").strip().casefold()
            rows = self.storage.repo.files(collection.id, query, limit, 0)
            return {"collection_id": collection.id, "items": [file_meta(row) for row in rows]}

        if operation == "read_file":
            file_id = arguments.get("file_id")
            if not isinstance(file_id, str) or not file_id.strip():
                raise AppError("STORAGE_FILE_NOT_FOUND")
            row, text = self._read_row_text(collection, file_id)
            return {
                "file_id": row.id,
                "collection_id": collection.id,
                "name": row.name,
                "content_type": row.content_type,
                "size": row.size,
                "text": text,
            }

        if operation == "write_file":
            max_write = min(MAX_WRITE_BYTES, config.storage_max_file_mb() * 1024 * 1024)
            filename = arguments.get("filename")
            if not isinstance(filename, str):
                raise AppError("STORAGE_NAME_INVALID")
            clean_name, mime, payload = storage_files.encode_bounded_text(filename, arguments.get("content"), max_write)
            if dry_run:
                return {
                    "file_id": "dry_run",
                    "collection_id": collection.id,
                    "name": clean_name,
                    "content_type": mime,
                    "size": len(payload),
                    "dry_run": True,
                }
            idem = None
            if operation_id:
                digest = sha256(f"{run_id}:{operation_id}".encode("utf-8")).hexdigest()[:40]
                idem = f"wf_{digest}"
            item = self.storage.upload(actor, collection.id, clean_name, mime, BytesIO(payload), idem)
            if self.audit is not None:
                self.audit.record(
                    actor, "storage.workflow_write", "storage_collection", collection.id,
                    workflow_id=workflow_id, file_id=item["id"], name=item["name"],
                )
            return {
                "file_id": item["id"],
                "collection_id": collection.id,
                "name": item["name"],
                "content_type": item["content_type"],
                "size": item["size"],
                "created": item["created"],
            }

        raise AppError("BAD_REQUEST")
