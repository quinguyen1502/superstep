"""Domain dispatch and authorization checks for the Studio Authoring MCP server."""
from __future__ import annotations

from io import BytesIO

from ..core import config
from ..core.errors import AppError
from ..engine import storage_files
from ..engine.studio_mcp_schemas import TOOLS, capabilities_payload
from . import demo_service
from .storage_library import file_meta
from .storage_runtime import MAX_WRITE_BYTES

MAX_LIMIT = 100
MAX_UPSERT_ROWS = 50
_BY_NAME = {tool["name"]: tool for tool in TOOLS}


def _norm_column(col: dict) -> dict:
    if not isinstance(col, dict):
        raise AppError("BAD_REQUEST")
    out = {
        "key": col.get("key", ""),
        "label": col.get("label") or col.get("key") or "",
        "kind": col.get("kind", "text"),
        "required": bool(col.get("required", False)),
        "unique": bool(col.get("unique", False)),
        "default": col.get("default"),
        "options": list(col.get("options") or []),
    }
    for extra in ("formula", "relation", "validation_rules", "display_format"):
        if extra in col and col[extra] is not None:
            out[extra] = col[extra]
    return out


def _req_str(args: dict, key: str) -> str:
    val = args.get(key)
    if not isinstance(val, str) or not val.strip():
        raise AppError("BAD_REQUEST")
    return val.strip()


def _bounded_int(val, default: int, minimum: int, maximum: int) -> int:
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int):
        raise AppError("BAD_REQUEST")
    return max(minimum, min(maximum, val))


class StudioMcpService:
    """Executes non-destructive Studio authoring tools with OAuth/PAT scope and demo checks."""

    def __init__(
        self,
        *,
        workflows,
        templates,
        tests,
        datasets,
        dataset_rows,
        dataset_access,
        credentials,
        knowledge,
        mcp,
        storage,
        storage_runtime=None,
        channels,
    ):
        self.workflows = workflows
        self.templates = templates
        self.tests = tests
        self.datasets = datasets
        self.dataset_rows = dataset_rows
        self.dataset_access = dataset_access
        self.credentials = credentials
        self.knowledge = knowledge
        self.mcp = mcp
        self.storage = storage
        self.storage_runtime = storage_runtime
        self.channels = channels

    @staticmethod
    def list_tools() -> list[dict]:
        return list(TOOLS)

    def call_tool(self, uid: str, scopes: set[str], name: str, arguments: dict | None = None) -> dict:
        spec = _BY_NAME.get(name)
        if spec is None:
            raise AppError("BAD_REQUEST")
        if spec["scope"] not in scopes:
            raise AppError("OAUTH_SCOPE_REQUIRED", scope=spec["scope"])
        if not spec["read_only"] and config.demo_mode() and demo_service.is_visitor(uid):
            raise AppError("DEMO_READ_ONLY")
        args = arguments if isinstance(arguments, dict) else {}
        if arguments is not None and not isinstance(arguments, dict):
            raise AppError("BAD_REQUEST")

        handlers = {
            "studio_get_capabilities": self._get_capabilities,
            "studio_list_resources": self._list_resources,
            "studio_list_templates": self._list_templates,
            "studio_get_template": self._get_template,
            "studio_list_workflows": self._list_workflows,
            "studio_get_workflow": self._get_workflow,
            "studio_validate_workflow": self._validate_workflow,
            "studio_list_datasets": self._list_datasets,
            "studio_get_dataset": self._get_dataset,
            "studio_query_dataset_rows": self._query_dataset_rows,
            "studio_export_workflow": self._export_workflow,
            "studio_apply_template": self._apply_template,
            "studio_save_workflow": self._save_workflow,
            "studio_create_dataset": self._create_dataset,
            "studio_add_dataset_column": self._add_dataset_column,
            "studio_upsert_dataset_rows": self._upsert_dataset_rows,
            "studio_grant_workflow_dataset": self._grant_workflow_dataset,
            "studio_run_workflow_tests": self._run_workflow_tests,
            "studio_list_storage_collections": self._list_storage_collections,
            "studio_list_storage_files": self._list_storage_files,
            "studio_read_storage_file": self._read_storage_file,
            "studio_create_storage_collection": self._create_storage_collection,
            "studio_upload_storage_text_file": self._upload_storage_text_file,
            "studio_grant_storage_workflow": self._grant_storage_workflow,
        }
        return handlers[name](uid, args)

    def _get_capabilities(self, _uid: str, _args: dict) -> dict:
        return capabilities_payload()

    def _list_resources(self, uid: str, args: dict) -> dict:
        kind = args.get("kind") or "all"
        valid = {"all", "credentials", "knowledge_bases", "mcp_servers", "storage_collections", "channels", "datasets"}
        if kind not in valid:
            raise AppError("BAD_REQUEST")
        want = (lambda k: kind in ("all", k))
        out: dict = {}
        if want("credentials"):
            out["credentials"] = [
                {"id": c["id"], "name": c["name"], "provider": c["provider"], "base_url": c["base_url"], "hint": c["hint"]}
                for c in self.credentials.list(uid)
            ]
        if want("knowledge_bases"):
            out["knowledge_bases"] = [
                {"id": kb["id"], "name": kb["name"], "description": kb.get("description"),
                 "model": kb.get("model"), "documents": kb.get("documents", 0), "chunks": kb.get("chunks", 0)}
                for kb in self.knowledge.list(uid)
            ]
        if want("mcp_servers"):
            out["mcp_servers"] = [
                {"id": s["id"], "name": s["name"], "scope": s["scope"], "transport": s["transport"],
                 "adapter": s.get("adapter"), "tools": [t.get("name") for t in (s.get("tools") or []) if isinstance(t, dict)]}
                for s in self.mcp.list(uid).get("servers", [])
            ]
        if want("storage_collections"):
            try:
                cols = self.storage.list_collections(uid, 50, 0).get("items", [])
            except AppError as exc:
                if exc.code != "STORAGE_DISABLED":
                    raise
                cols = []
            out["storage_collections"] = [{"id": c["id"], "name": c["name"], "team_id": c.get("team_id")} for c in cols]
        if want("channels"):
            out["channels"] = [
                {"id": ch["id"], "kind": ch["kind"], "scope": ch["scope"], "name": ch.get("name"), "hint": ch.get("hint")}
                for ch in self.channels.list(uid).get("channels", [])
            ]
        if want("datasets"):
            out["datasets"] = self.datasets.list(uid, 50, 0).get("items", [])
        return out

    def _list_templates(self, uid: str, _args: dict) -> dict:
        return {"items": self.templates.list(uid)}

    def _get_template(self, uid: str, args: dict) -> dict:
        tid = _req_str(args, "template_id")
        return self.templates.export(tid, uid)

    def _list_workflows(self, uid: str, _args: dict) -> dict:
        return {"items": self.workflows.list(uid)}

    def _get_workflow(self, uid: str, args: dict) -> dict:
        return self.workflows.get(_req_str(args, "workflow_id"), uid)

    def _validate_workflow(self, uid: str, args: dict) -> dict:
        wf = args.get("workflow")
        if not isinstance(wf, dict):
            raise AppError("BAD_REQUEST")
        res = self.workflows.checked(wf, uid, wf.get("id"))
        return {"valid": not res["errors"], **res}

    def _list_datasets(self, uid: str, args: dict) -> dict:
        limit = _bounded_int(args.get("limit"), 50, 1, MAX_LIMIT)
        offset = _bounded_int(args.get("offset"), 0, 0, 100_000)
        return self.datasets.list(uid, limit, offset)

    def _get_dataset(self, uid: str, args: dict) -> dict:
        did = _req_str(args, "dataset_id")
        detail = self.datasets.get(uid, did)
        try:
            grants = self.dataset_access.list(uid, did).get("grants", [])
        except AppError as exc:
            if exc.code != "DATASET_MANAGE_DENIED":
                raise
            grants = []
        return {**detail, "grants": grants}

    def _query_dataset_rows(self, uid: str, args: dict) -> dict:
        did = _req_str(args, "dataset_id")
        filters = args.get("filters") or []
        sorts = args.get("sorts") or []
        filter_mode = args.get("filter_mode") or "and"
        if not isinstance(filters, list) or not isinstance(sorts, list) or filter_mode not in ("and", "or"):
            raise AppError("BAD_REQUEST")
        search = args.get("search")
        if search is not None and not isinstance(search, str):
            raise AppError("BAD_REQUEST")
        limit = _bounded_int(args.get("limit"), 25, 1, MAX_LIMIT)
        offset = _bounded_int(args.get("offset"), 0, 0, 100_000)
        return self.dataset_rows.query(
            uid, did, filters=filters, fields=None, search=search, sort=None, descending=False,
            limit=limit, offset=offset, filter_mode=filter_mode, sorts=sorts, include_total=True,
        )

    def _export_workflow(self, uid: str, args: dict) -> dict:
        wid = _req_str(args, "workflow_id")
        lang = args.get("language") or "python"
        version = args.get("version")
        if version is not None and (isinstance(version, bool) or not isinstance(version, int) or version < 1):
            raise AppError("BAD_REQUEST")
        return self.workflows.export(wid, uid, version=version, language=str(lang))

    def _apply_template(self, uid: str, args: dict) -> dict:
        tid = _req_str(args, "template_id")
        name = args.get("name")
        if name is not None and not isinstance(name, str):
            raise AppError("BAD_REQUEST")
        return self.templates.use(tid, uid, name=name)

    def _save_workflow(self, uid: str, args: dict) -> dict:
        wf = args.get("workflow")
        if not isinstance(wf, dict):
            raise AppError("BAD_REQUEST")
        return self.workflows.save(wf, uid)

    def _create_dataset(self, uid: str, args: dict) -> dict:
        name = _req_str(args, "name")
        cols = args.get("columns")
        if not isinstance(cols, list) or not cols:
            raise AppError("BAD_REQUEST")
        desc = args.get("description")
        team_id = args.get("team_id")
        return self.datasets.create(
            uid, name=name, description=desc if isinstance(desc, str) else None,
            team_id=team_id if isinstance(team_id, str) else None,
            columns=[_norm_column(col) for col in cols],
        )

    def _add_dataset_column(self, uid: str, args: dict) -> dict:
        did = _req_str(args, "dataset_id")
        rev = args.get("revision")
        if isinstance(rev, bool) or not isinstance(rev, int) or rev < 1:
            raise AppError("BAD_REQUEST")
        col = args.get("column")
        if not isinstance(col, dict):
            raise AppError("BAD_REQUEST")
        return self.datasets.add_column(uid, did, column=_norm_column(col), revision=rev)

    def _upsert_dataset_rows(self, uid: str, args: dict) -> dict:
        did = _req_str(args, "dataset_id")
        rows = args.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_UPSERT_ROWS:
            raise AppError("BAD_REQUEST")
        key = args.get("key")
        if key is not None and not isinstance(key, str):
            raise AppError("BAD_REQUEST")
        rev = args.get("schema_revision")
        if rev is not None and (isinstance(rev, bool) or not isinstance(rev, int) or rev < 1):
            raise AppError("BAD_REQUEST")
        saved, inserted, updated = [], 0, 0
        for item in rows:
            if not isinstance(item, dict):
                raise AppError("BAD_REQUEST")
            res = self.dataset_rows.save(uid, did, values=item, schema_revision=rev, key=key)
            saved.append(res["row"])
            if res["inserted"]:
                inserted += 1
            else:
                updated += 1
        return {"saved": saved, "inserted": inserted, "updated": updated}

    def _grant_workflow_dataset(self, uid: str, args: dict) -> dict:
        did = _req_str(args, "dataset_id")
        wid = _req_str(args, "workflow_id")
        perm = args.get("permission") or "read"
        if perm not in ("read", "write", "read_write"):
            raise AppError("BAD_REQUEST")
        # Studio MCP grants are strictly non-destructive: allow_delete is forced False.
        return self.dataset_access.grant(uid, did, wid, perm, allow_delete=False)

    def _run_workflow_tests(self, uid: str, args: dict) -> dict:
        wid = _req_str(args, "workflow_id")
        suite_id = args.get("suite_id")
        if suite_id is not None:
            if not isinstance(suite_id, str) or not suite_id.strip():
                raise AppError("BAD_REQUEST")
            return self.tests.suite(wid, suite_id.strip(), uid)
        created = None
        if args.get("create_case") is not None:
            created = self.tests.create(wid, uid, args["create_case"])
        body: dict = {"mock": bool(args.get("mock", True))}
        if args.get("test_ids") is not None:
            body["test_ids"] = args["test_ids"]
        if args.get("version") is not None:
            body["version"] = args["version"]
        suite = self.tests.run(wid, uid, body)
        return {**({"created_case": created} if created is not None else {}), "suite": suite}

    def _list_storage_collections(self, uid: str, args: dict) -> dict:
        limit = _bounded_int(args.get("limit"), 50, 1, MAX_LIMIT)
        offset = _bounded_int(args.get("offset"), 0, 0, 100_000)
        return self.storage.list_collections(uid, limit, offset)

    def _list_storage_files(self, uid: str, args: dict) -> dict:
        cid = _req_str(args, "collection_id")
        query = args.get("q")
        if query is not None and not isinstance(query, str):
            raise AppError("BAD_REQUEST")
        limit = _bounded_int(args.get("limit"), 50, 1, MAX_LIMIT)
        offset = _bounded_int(args.get("offset"), 0, 0, 100_000)
        return self.storage.list_files(uid, cid, query or "", limit, offset)

    def _read_storage_file(self, uid: str, args: dict) -> dict:
        cid = _req_str(args, "collection_id")
        fid = _req_str(args, "file_id")
        max_kb = config.storage_read_max_kb()
        max_bytes = max_kb * 1024
        row, chunks = self.storage.download(uid, cid, fid)
        if row.size > max_bytes:
            raise AppError("STORAGE_FILE_TOO_LARGE", max_kb=max_kb)
        text = storage_files.decode_bounded_text(row.name, row.content_type, chunks, max_bytes)
        return {"file": file_meta(row), "text": text}

    def _create_storage_collection(self, uid: str, args: dict) -> dict:
        name = _req_str(args, "name")
        team_id = args.get("team_id")
        if team_id is not None and not isinstance(team_id, str):
            raise AppError("BAD_REQUEST")
        return self.storage.create_collection(uid, name, team_id)

    def _upload_storage_text_file(self, uid: str, args: dict) -> dict:
        cid = _req_str(args, "collection_id")
        name = _req_str(args, "name")
        upload_key = args.get("upload_key")
        if upload_key is not None and not isinstance(upload_key, str):
            raise AppError("BAD_REQUEST")
        clean_name, mime, raw = storage_files.encode_bounded_text(name, args.get("content"), MAX_WRITE_BYTES)
        return self.storage.upload(uid, cid, clean_name, mime, BytesIO(raw), upload_key)

    def _grant_storage_workflow(self, uid: str, args: dict) -> dict:
        cid = _req_str(args, "collection_id")
        wid = _req_str(args, "workflow_id")
        perm = args.get("permission") or "read"
        if self.storage_runtime is None:
            raise AppError("STORAGE_DISABLED")
        return self.storage_runtime.grant(uid, cid, wid, perm)
