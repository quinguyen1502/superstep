"""Workflow CRUD with ownership, naming rules and validation."""
from __future__ import annotations
import json, time, uuid
from sqlalchemy.exc import IntegrityError
from ..core import config
from ..core import permissions as P
from ..core.dataset_types import SNAPSHOT_MAX_ROWS
from ..core.errors import AppError
from ..engine import dataset_export, dataset_nodes, exporters, handoffs, project_export, storage_files, subgraphs
from ..engine.export_common import slug
from ..engine.issues import issues_of
from ..engine.examples import EXAMPLE
from ..models import Workflow, WorkflowVersion
from ..repositories import RunRepository, WorkflowRepository, WorkflowVersionRepository
from .workflow_diff import diff_workflows
from .naming import clean_name, unique_name


VERSION_RETRIES = 3
PAGE_MAX = 200
READ_ONLY = ("id", "access", "mine", "owner_email", "version", "updated")  # response-only fields, never stored
BINDING_BACKENDS = {"superstep", "sqlite", "postgresql"}


def _dumps(d) -> str: return json.dumps(d, ensure_ascii=False)
def new_id() -> str: return uuid.uuid4().hex[:8]


class WorkflowService:
    def __init__(self, workflows: WorkflowRepository, runs: RunRepository, versions: WorkflowVersionRepository | None = None,
                 access=None, shares=None, users=None, teams=None, audit=None, tests=None, chat_triggers=None, chat_sessions=None,
                 jobs=None, export_resources=None, dataset_runtime=None, storage_runtime=None, code_environment=None):
        self.repo, self.runs, self.versions = workflows, runs, versions
        self.access, self.shares, self.users = access, shares, users
        self.teams, self.audit = teams, audit  # TeamRepository, AuditService # AccessService etc.; None = owner-only
        self.tests = tests  # WorkflowTestRepository (optional): test cases and results go with the workflow
        self.chat_sessions = chat_sessions  # ChatSessionRepository (optional): and its chats
        self.chat_triggers = chat_triggers  # ChatTriggerRepository (optional): so do its chat triggers
        self.jobs = jobs  # deletes LangSmith feedback when the workflow's ratings go (optional)
        self.dataset_runtime = dataset_runtime
        self.storage_runtime = storage_runtime
        self.code_environment = code_environment
        self.export_resources = export_resources  # mark runtime-only resources for explicit export placeholders

    # -- persistence: every write goes through here so versions stay in sync --
    def _write(self, wid: str, name: str, wf: dict, uid: str, *, new: bool = True, note: str | None = None,
               before: dict | None = None) -> None:
        """`before` is the graph the code is compared with for `code.write`: the stored one by default."""
        if self.access is not None:
            if before is None and not new: before = json.loads((self.repo.get(wid) or Workflow(data="{}")).data or "{}")
            self.access.require_code(uid, before, wf)
            self.access.require_auto(uid, uid if new else (self.repo.get(wid) or Workflow(owner=uid)).owner, before, wf)
        if self.dataset_runtime is not None:
            self.dataset_runtime.authorize_changes(uid, None if new else before, wf)
        if self.storage_runtime is not None:
            self.storage_runtime.authorize_changes(uid, None if new else before, wf)
        if dataset_nodes.bindings(wf) or dataset_nodes.DRY_RUN in wf:
            wf = dataset_nodes.strip_runtime_scope(wf)
        if storage_files.bindings(wf):
            wf = storage_files.strip_runtime_scope(wf)
        data, now = _dumps(wf), time.time()
        if new: self.repo.save(wid, name, data, now, uid)
        else: self.repo.update_name(wid, name, data, now)
        if self.versions is None: return
        last = self.versions.latest(wid)
        if last is not None and last.data == data: return  # nothing changed: no new version
        for attempt in range(VERSION_RETRIES):  # two concurrent saves can pick the same number: retry with the next one
            n = self.versions.next_number(wid)
            try:
                self.versions.add(WorkflowVersion(id=f"{wid}-v{n}", workflow_id=wid, version=n, name=name, data=data,
                                                  author=uid, created=now, note=note)); break
            except IntegrityError:
                if attempt + 1 == VERSION_RETRIES: raise
        if (keep := config.version_keep()): self.versions.prune(wid, keep)  # retention (runs keep their versions)

    def write_as(self, wid: str, name: str, wf: dict, uid: str, note: str | None = None) -> None:
        """A versioned in-place write by another service (ownership transfer); the owner column is untouched."""
        self._write(wid, name, wf, uid, new=False, note=note)

    def _versions(self) -> WorkflowVersionRepository:
        if self.versions is None: raise RuntimeError("versioning not configured")
        return self.versions

    def _version(self, wid: str, n: int) -> WorkflowVersion:
        v = self._versions().get(wid, n)
        if v is None: raise AppError("VERSION_NOT_FOUND")
        return v

    def list_versions(self, wid: str, uid: str, limit: int = 50, offset: int = 0) -> dict:
        """One page, newest first: {items, total, limit, offset}."""
        self.owned(wid, uid); repo = self._versions()
        limit, offset = max(1, min(PAGE_MAX, int(limit))), max(0, int(offset))
        latest = repo.latest(wid); rows = repo.list_with_authors(wid, limit, offset)
        latest = latest.version if latest else None
        items = [{"version": v.version, "name": v.name, "created": v.created, "author_email": e, "note": v.note,
                 "node_count": len(json.loads(v.data or "{}").get("nodes", [])), "current": v.version == latest} for v, e in rows]
        return {"items": items, "total": repo.count(wid), "limit": limit, "offset": offset, "children_changed": self.children_changed(wid, uid)}

    def children_changed(self, wid: str, uid: str) -> list[dict]:
        """Subgraph and workflow tool children saved after this workflow's latest version (their changes apply to its next runs)."""
        if self.versions is None: return []
        w = self.repo.get(wid); mine = self.versions.latest(wid)
        if w is None or mine is None: return []
        out = []
        for ref in dict.fromkeys(ref for _, ref in subgraphs.all_refs(json.loads(w.data or "{}"))):
            c = self.versions.latest(ref) if ref else None
            if c is not None and c.created > mine.created and (self.access is None or self.access.may(ref, uid)):
                out.append({"id": ref, "name": c.name, "version": c.version, "at": c.created})
        return out

    def get_version(self, wid: str, n: int, uid: str) -> dict:
        self.owned(wid, uid); v = self._version(wid, n)
        return {"version": v.version, "created": v.created, "note": v.note, "workflow": {"id": wid, **json.loads(v.data or "{}")}}

    def diff_versions(self, wid: str, a: int, b: int, uid: str) -> dict:
        self.owned(wid, uid)
        va, vb = self._version(wid, a), self._version(wid, b)
        return {"a": a, "b": b, **diff_workflows(json.loads(va.data or "{}"), json.loads(vb.data or "{}"))}

    def restore_version(self, wid: str, n: int, uid: str) -> dict:
        """Copy version n's graph into the workflow as a NEW latest version (history is never rewritten).
        The current name is kept so restoring can't collide with another workflow's name."""
        w = self.owned(wid, uid, P.EDIT); old = json.loads(self._version(wid, n).data or "{}")
        cur = json.loads(w.data or "{}")
        wf = {**old, "name": w.name}
        if cur.get("source"): wf["source"] = cur["source"]
        before = self._versions().latest(wid)
        self._write(wid, w.name, wf, uid, new=False, note=f"Restored from v{n}")
        after = self._versions().latest(wid)
        # restoring content identical to the current version is a no-op: no new version (the UI says so)
        return {"id": wid, "version": after.version, "unchanged": before is not None and after.id == before.id, "workflow": {"id": wid, **wf}}

    def current_version(self, wid: str) -> tuple[int, dict] | None:
        """(number, data) of the latest stored version, used to tag runs."""
        if self.versions is None: return None
        v = self.versions.latest(wid)
        return (v.version, json.loads(v.data or "{}")) if v else None

    def python(self, wid: str, uid: str, version: int | None = None) -> dict:
        return self.export(wid, uid, version, "python")

    def _export_source(self, wid: str, uid: str, version: int | None, language: str):
        """Saved graph, children and dataset contract for one export. Dataset visibility is the caller's."""
        exporter = exporters.EXPORTERS.get(language)
        if exporter is None:
            raise AppError("EXPORT_LANGUAGE_UNSUPPORTED", language=str(language)[:40], supported=", ".join(exporters.EXPORTERS))
        w = self.owned(wid, uid)
        cur = self.current_version(wid) if version is None else (version, json.loads(self._version(wid, version).data or "{}"))
        n, wf = cur if cur else (None, json.loads(w.data or "{}"))
        if wf.get("source"):
            raise AppError("PYTHON_EXPORT_UNAVAILABLE" if language == "python" else "TYPESCRIPT_EXPORT_UNAVAILABLE")
        load = self._loader(uid)
        if (errs := subgraphs.check(wf, load, wid)):
            raise AppError("WORKFLOW_INVALID", details=errs)
        children: dict = {}

        def collect(g: dict) -> None:  # subgraphs and workflow tools' workflows, every level
            for _, ref in subgraphs.all_refs(g):
                if ref and ref not in children:
                    children[ref] = load(ref) or {}
                    collect(children[ref])

        collect(wf)
        for graph in (wf, *children.values()):
            for node in graph.get("nodes", []):
                data = node.get("data") or {}
                if node.get("type") == "tool" and data.get("mode") == "code" and data.get("environment_version_id") is not None:
                    raise AppError("CODE_ENVIRONMENT_EXPORT_UNAVAILABLE", node=data.get("label") or node.get("id"))
                if node.get("type") == "llm" and storage_files.binding_of(data) is not None:
                    raise AppError("STORAGE_EXPORT_UNAVAILABLE", node=data.get("label") or node.get("id"))
        managed_placeholders = bool(self.export_resources([wf, *children.values()])) if self.export_resources is not None else False
        case = (self.tests.list_for_workflow(wid) or [None])[0] if self.tests is not None else None
        example = {"input": json.loads(case.input), "answers": json.loads(case.answers)} if case else None
        datasets = dataset_export.prepare(
            [wf, *children.values()], lambda dataset_id: self.dataset_runtime.access.datasets.get(uid, dataset_id)["columns"],
            phase3=True,
        ) if self.dataset_runtime is not None else None
        return exporter, w, n, wf, children, example, managed_placeholders, datasets

    def export(self, wid: str, uid: str, version: int | None = None, language: str = exporters.DEFAULT) -> dict:
        """The workflow's latest version (or `version`) as a readable LangGraph file in `language`: Python (,
        ) or TypeScript / LangGraph.js. Subgraph children come with the viewer's access,
        as in a run; the first test case is the example input."""
        exporter, w, n, wf, children, example, managed_placeholders, datasets = self._export_source(wid, uid, version, language)
        out = exporter.write(wf, w.name, n, children, example, datasets=datasets)
        return {"language": exporter.id, "media_type": exporter.media_type, "filename": out.filename, "version": n,
                "code": out.code, "nodes": out.nodes, "managed_placeholders": managed_placeholders,
                **({"dataset_bindings": out.dataset_bindings, "snapshot_max_rows": SNAPSHOT_MAX_ROWS} if out.dataset_bindings else {})}

    def _binding_backends(self, datasets, requested: list[str] | None) -> dict[str, str]:
        if not requested:
            return {}
        names = set((datasets.bindings if datasets is not None else {}))
        choices: dict[str, str] = {}
        for item in requested:
            name, sep, backend = item.partition(":")
            if not sep or name not in names or backend not in BINDING_BACKENDS or name in choices:
                raise AppError("DATASET_BINDING_INVALID", setting=name or "backend")
            choices[name] = backend
        return choices

    def _snapshot_document(self, uid: str, datasets, choices: dict[str, str], requested: list[str]) -> dict:
        if datasets is None:
            raise AppError("DATASET_SNAPSHOT_INVALID", binding=requested[0])
        reverse = {alias: dataset_id for dataset_id, alias in datasets.aliases.items()}
        selected = []
        seen: set[str] = set()
        for name in requested:
            if name in seen:
                continue
            seen.add(name)
            if name not in reverse or choices.get(name) not in {"sqlite", "postgresql"}:
                raise AppError("DATASET_SNAPSHOT_INVALID", binding=name)
            columns = datasets.bindings[name]["columns"]
            contract = {"version": 1, "columns": {column["key"]: {**column, "options": sorted(column.get("options") or [])} for column in columns}}
            rows = self.dataset_runtime.rows.export_rows(uid, reverse[name], SNAPSHOT_MAX_ROWS + 1)
            if len(rows) > SNAPSHOT_MAX_ROWS:
                raise AppError("DATASET_SNAPSHOT_TOO_LARGE", max=SNAPSHOT_MAX_ROWS)
            selected.append({"binding": name, "contract": contract, "rows": [{"id": row["id"], "values": {key: row["values"].get(key) for key in contract["columns"]}} for row in rows]})
        return {"version": 1, "snapshots": selected}

    def export_project(self, wid: str, uid: str, version: int | None = None, language: str = exporters.DEFAULT,
                       backends: list[str] | None = None, snapshots: list[str] | None = None) -> dict:
        """The export as a runnable LangGraph project (a zip for `langgraph dev` and LangSmith Studio)."""
        exporter, w, n, wf, children, example, _managed, datasets = self._export_source(wid, uid, version, language)
        out = exporter.write(wf, w.name, n, children, example, datasets=datasets)
        choices = self._binding_backends(datasets, backends)
        if datasets is not None:
            for name, binding in datasets.bindings.items():
                for column in binding["columns"]:
                    if relation := column.get("relation"):
                        target = relation["target_binding"]
                        if choices.get(name, "superstep") != choices.get(target, "superstep"):
                            raise AppError("DATASET_BINDING_INVALID", setting=target)
        payload = self._snapshot_document(uid, datasets, choices, snapshots) if snapshots else None
        return {"filename": f"{slug(w.name, 'workflow').replace('_', '-')}-{exporter.id}.zip",
                "content": project_export.to_project(exporter.id, out.code, w.name, out.dataset_bindings, choices, payload)}

    def owned(self, wid: str, uid: str, action: str = P.VIEW) -> Workflow:
        """The workflow if `uid` may perform `action` on it (owner, share or admin, )."""
        if self.access is not None: return self.access.workflow(wid, uid, action)
        w = self.repo.get_owned(wid, uid)
        if w is None: raise AppError("WORKFLOW_NOT_FOUND")
        return w

    def _require(self, uid: str, permission: str) -> None:
        if self.access is not None: self.access.require(uid, permission)

    def _emails(self, ids) -> dict[str, str]:
        return {i: u.email for i, u in self.users.by_ids(list(set(ids))).items()} if self.users is not None else {}

    def _version_number(self, wid: str) -> int:
        """Latest stored version, or 0 when this workflow has no version row."""
        if self.versions is None: return 0
        latest = self.versions.latest(wid)
        return latest.version if latest else 0

    def list(self, uid: str, all_: bool = False) -> list[dict]:
        """Own and shared workflows with the caller's access; `all_` lists every workflow for admins."""
        rows = self.access.visible(uid, all_) if self.access is not None else [(w, "owner") for w in self.repo.list_for_owner(uid)]
        emails = self._emails(w.owner for w, _ in rows)
        out = []
        for w, acc in rows:
            last = self.runs.last_for_workflow(w.id); d = json.loads(w.data or "{}")
            out.append({"id": w.id, "name": w.name, "updated": w.updated, "node_count": len(d.get("nodes", [])),
                        "last_run_status": last.status if last else None, "last_run_at": last.started if last else None,
                        "access": acc, "mine": w.owner == uid, "owner_email": emails.get(w.owner),
                        "version": self._version_number(w.id)})
        return out

    def get(self, wid: str, uid: str) -> dict:
        w = self.owned(wid, uid)
        acc = self.access.access_of(w, uid) if self.access is not None else "owner"
        return {"id": w.id, **json.loads(w.data or "{}"), "access": acc, "mine": w.owner == uid,
                "owner_email": self._emails([w.owner]).get(w.owner), "updated": w.updated,
                "version": self._version_number(w.id)}

    def save(self, wf: dict, uid: str) -> dict:
        wid = wf.get("id") or new_id()
        wf = {k: v for k, v in wf.items() if k not in READ_ONLY}
        ex = self.repo.get(wid)
        if ex:
            if self.access is not None: self.owned(wid, uid, P.EDIT)  # editors of a shared workflow save it in place
            elif ex.owner != uid: raise AppError("WORKFLOW_FORBIDDEN")
        else: self._require(uid, P.WORKFLOWS_CREATE)
        old = json.loads(ex.data or "{}") if ex else {}
        wf["name"] = clean_name(wf.get("name", "Untitled workflow"))
        if not ex: wf["name"] = unique_name(self.repo.names_for_owner(uid), wf["name"])
        if (bad := handoffs.refusal(wf)): raise AppError(bad[0], **bad[1])  # hand-off targets
        wf.pop("source", None)  # never trust client-provided source metadata
        if old.get("source"): wf["source"] = old["source"]
        self._write(wid, wf.get("name", "Untitled"), wf, uid, new=not ex, before=old)  # the owner never changes
        return {"id": wid, **({"errors": [], "issues": []} if wf.get("source") else self.checked(wf, uid, wid))}

    def validate(self, wf: dict, uid: str, wid=None):
        """Static checks, with subgraph references resolved against this user's workflows."""
        return subgraphs.validate_with(wf, self._loader(uid), wid or wf.get("id"), code_environment=self.code_environment)

    def checked(self, wf: dict, uid: str, wid=None) -> dict:
        """The static checks as the API sends them: English `errors`, and their codes for the editor."""
        errs = self.validate(wf, uid, wid)
        return {"errors": errs, "issues": issues_of(errs)}

    def _loader(self, uid: str):
        """Subgraph references resolve to workflows this user can open (own, shared, any for admins; )."""
        def load(ref: str):
            if self.access is not None: row = self.repo.get(ref) if self.access.may(ref, uid) else None
            else: row = self.repo.get_owned(ref, uid)
            return json.loads(row.data or "{}") if row else None
        return load

    def rename(self, wid: str, name: str, uid: str) -> dict:
        w = self.owned(wid, uid, P.EDIT); name = clean_name(name)
        if name in self.repo.names_for_owner(w.owner, exclude=wid): raise AppError("WORKFLOW_NAME_TAKEN")
        d = json.loads(w.data or "{}"); d["name"] = name
        self._write(wid, name, d, uid, new=False)
        return {"ok": True, "name": name}

    def duplicate(self, wid: str, uid: str) -> dict:
        w = self.owned(wid, uid); self._require(uid, P.WORKFLOWS_CREATE); d = json.loads(w.data or "{}")
        d["name"] = unique_name(self.repo.names_for_owner(uid), w.name or "")
        nid = new_id(); self._write(nid, d["name"], d, uid, before=d)  # a copy writes no new code
        return {"id": nid, "name": d["name"]}

    def dependents(self, wid: str, uid: str) -> list[dict]:
        """Workflows that embed `wid` as a subgraph or call it as an Agent tool. Names are shown only where the caller has
        access."""
        out = []
        for w in self.repo.referencing(wid):
            if any(ref == wid for _, ref in subgraphs.all_refs(json.loads(w.data or "{}"))):
                vis = self.access is None or self.access.may(w.id, uid)
                out.append({"id": w.id if vis else None, "name": w.name if vis else None})
        return out

    def delete(self, wid: str, uid: str, force: bool = False) -> dict:
        """Refuses (WORKFLOW_IN_USE with the dependents) while other workflows embed this one, unless `force`."""
        w = self.owned(wid, uid, P.DELETE)
        deps = self.dependents(wid, uid)
        if deps and not force: raise AppError("WORKFLOW_IN_USE", details={"count": len(deps), "dependents": deps}, count=len(deps))
        self.repo.delete(wid); self.runs.delete_for_workflow(wid)
        if self.teams is not None: self.teams.delete_shares_for_workflow(wid)
        if self.audit is not None and (deps or w.owner != uid): self.audit.record(uid, "workflow.delete", "workflow", wid, w.name, dependents=len(deps))
        if self.shares is not None: self.shares.delete_for_workflow(wid)
        if self.versions is not None: self.versions.delete_for_workflow(wid)
        if self.tests is not None: self.tests.delete_for_workflow(wid)
        if self.chat_triggers is not None: self.chat_triggers.delete_for_workflow(wid)
        if self.chat_sessions is not None:
            from .chat_session_service import enqueue_feedback_deletes
            fids = self.chat_sessions.feedback_ids_for_workflow(wid)
            self.chat_sessions.delete_for_workflow(wid)
            enqueue_feedback_deletes(self.jobs, fids)
        return {"ok": True}

    def create(self, wf: dict, uid: str) -> str:
        """Insert a workflow as-is (used by repo import finalize)."""
        self._require(uid, P.WORKFLOWS_CREATE); wid = new_id(); self._write(wid, wf["name"], wf, uid); return wid

    def seed_example(self, uid: str, wid: str | None = None) -> str:
        return self.seed(uid, wid or new_id(), dict(EXAMPLE))

    def seed(self, uid: str, wid: str, wf: dict) -> str:
        """A start-up sample (the example, the public demo's samples): written as `uid`, no access check by the caller."""
        self._write(wid, wf["name"], wf, uid); return wid
