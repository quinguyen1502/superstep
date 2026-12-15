"""Exported Storage node, LLM attachment, and Agent Storage tool execution against a mock Public v1 API server."""
import io
import json
import os
import pathlib
import subprocess
import sys
import threading
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from app.engine import project_export as P, python_export as X, typescript_export as T
from test_python_export import E, F, KEYS, N
from test_typescript_export import DENO, DENO_ARGS, deno_env  # noqa: F401

LOG: list[dict] = []
COL_SECRET = "col-secret-id-99"
FILE_SECRET = "file-secret-id-42"
GOOD_TOKEN = "sttok_valid_123"
FILES = {
    FILE_SECRET: {
        "id": FILE_SECRET,
        "name": "guide.md",
        "content_type": "text/markdown",
        "bytes": b"# Policy\nRefunds arrive in 5 business days.\n",
        "created": 1700000000.0,
    },
    "file-csv-2": {
        "id": "file-csv-2",
        "name": "rates.csv",
        "content_type": "text/csv",
        "bytes": b"tier,days\nstandard,5\nexpress,2\n",
        "created": 1700000001.0,
    },
}


class StorageAPIHandler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: dict):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _auth_ok(self) -> bool:
        return self.headers.get("Authorization") == f"Bearer {GOOD_TOKEN}"

    def do_GET(self):
        parsed = urlsplit(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        LOG.append({"method": "GET", "path": parsed.path, "query": parsed.query, "auth": self.headers.get("Authorization")})
        if not self._auth_ok():
            return self._send(403, {"success": False, "data": None, "error": {"code": "STORAGE_TOKEN_SCOPE", "message": "Token denied"}})
        # /api/v1/storage/collections/<cid>/files[/<fid>[/download]]
        if len(parts) < 6 or parts[:4] != ["api", "v1", "storage", "collections"] or parts[5] != "files":
            return self._send(404, {"success": False, "data": None, "error": {"code": "NOT_FOUND", "message": "Bad path"}})
        cid = unquote(parts[4])
        if cid != "col-good":
            return self._send(403, {"success": False, "data": None, "error": {"code": "STORAGE_TOKEN_SCOPE", "message": "Wrong collection"}})
        if len(parts) == 6:
            qs = parse_qs(parsed.query)
            q = (qs.get("q") or [""])[0].lower()
            items = [
                {"id": f["id"], "name": f["name"], "content_type": f["content_type"], "size": len(f["bytes"]), "created": f["created"]}
                for f in FILES.values() if not q or q in f["name"].lower()
            ]
            return self._send(200, {"success": True, "data": {"items": items, "next_offset": None}, "error": None})
        fid = unquote(parts[6])
        row = FILES.get(fid)
        if row is None:
            return self._send(404, {"success": False, "data": None, "error": {"code": "STORAGE_FILE_NOT_FOUND", "message": "File missing"}})
        if len(parts) == 8 and parts[7] == "download":
            raw = row["bytes"]
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self._send(200, {"success": True, "data": {"id": row["id"], "name": row["name"], "content_type": row["content_type"], "size": len(row["bytes"]), "created": row["created"]}, "error": None})

    def do_POST(self):
        parsed = urlsplit(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        LOG.append({
            "method": "POST", "path": parsed.path, "auth": self.headers.get("Authorization"),
            "name": unquote(self.headers.get("X-File-Name") or ""), "ctype": self.headers.get("Content-Type"),
            "idem": self.headers.get("Idempotency-Key"), "body": raw.decode("utf-8", errors="replace"),
        })
        if not self._auth_ok():
            return self._send(403, {"success": False, "data": None, "error": {"code": "STORAGE_TOKEN_SCOPE", "message": "Token denied"}})
        if len(parts) != 6 or parts[:4] != ["api", "v1", "storage", "collections"] or parts[5] != "files" or unquote(parts[4]) != "col-good":
            return self._send(404, {"success": False, "data": None, "error": {"code": "NOT_FOUND", "message": "Bad path"}})
        name = unquote(self.headers.get("X-File-Name") or "")
        ctype = self.headers.get("Content-Type") or "text/plain"
        self._send(201, {"success": True, "data": {"id": "written-1", "name": name, "content_type": ctype, "size": len(raw), "created": 1700000010.0}, "error": None})

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def studio_storage():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), StorageAPIHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


def clean_env(base_env):
    return {
        k: v for k, v in base_env.items()
        if k not in KEYS and k != "PYTHONPATH" and not k.startswith(("SUPERSTEP_", "STORAGE_", "STUDIO_STORAGE_"))
    }


def run_code(lang: str, wf: dict, example: dict, tmp_path, extra: dict, deno_base=None):
    if lang == "python":
        code = X.to_python(wf, "StorageWF", 1, {}, example).code
        f = tmp_path / f"st_{uuid.uuid4().hex[:6]}.py"
        f.write_text(code)
        return code, subprocess.run(
            [sys.executable, "-I", str(f)], cwd=tmp_path, env={**clean_env(os.environ), **extra},
            capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
        )
    code = T.to_typescript(wf, "StorageWF", 1, {}, example).code
    f = tmp_path / f"st_{uuid.uuid4().hex[:6]}.ts"
    f.write_text(code)
    return code, subprocess.run(
        [DENO, "run", "-q", *DENO_ARGS, "--allow-env", "--allow-read", "--allow-sys", "--allow-net", str(f)],
        cwd=tmp_path, env={**clean_env(deno_base), **extra},
        capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL,
    )


@pytest.fixture(params=["python", "typescript"])
def lang_runner(request):
    lang = request.param
    deno_base = request.getfixturevalue("deno_env") if lang == "typescript" else None
    return lang, lambda wf, example, tmp_path, **extra: run_code(lang, wf, example, tmp_path, extra, deno_base)


WF_STORAGE_NODES = {
    "name": "Storage ops",
    "state": [F("fid"), F("note"), F("listed", "object"), F("read_static", "object"), F("read_dyn", "object"), F("written", "object")],
    "nodes": [
        N("start", "start"),
        N("ls", "storage", operation="list_files", collection_id=COL_SECRET, query="guide", limit=5, output_field="listed"),
        N("rs", "storage", operation="read_file", collection_id=COL_SECRET, source="file", file_id=FILE_SECRET, output_field="read_static"),
        N("rd", "storage", operation="read_file", collection_id=COL_SECRET, source="input", field="fid", output_field="read_dyn"),
        N("wr", "storage", operation="write_file", collection_id=COL_SECRET, filename="out.json", content={"summary": "{{state.note}}"}, output_field="written"),
        N("end", "end"),
    ],
    "edges": [E("start", "ls"), E("ls", "rs"), E("rs", "rd"), E("rd", "wr"), E("wr", "end")],
}


def test_storage_node_list_read_and_write(tmp_path, studio_storage, lang_runner):
    LOG.clear()
    _lang, runner = lang_runner
    ex = {"input": {"fid": "file-csv-2", "note": "All clear"}}
    code, p = runner(
        WF_STORAGE_NODES, ex, tmp_path,
        SUPERSTEP_URL=studio_storage, STORAGE_COLLECTION_1_ID="col-good",
        STORAGE_COLLECTION_1_TOKEN=GOOD_TOKEN, STORAGE_FILE_1_ID=FILE_SECRET, LLM_PROVIDER="",
    )
    assert p.returncode == 0, p.stderr
    assert COL_SECRET not in code and FILE_SECRET not in code
    assert "Refunds arrive in 5 business days." in p.stdout
    assert "standard,5" in p.stdout
    assert '"written"' in p.stdout and '"file_id": "written-1"' in p.stdout
    post = next(item for item in LOG if item["method"] == "POST")
    assert post["name"] == "out.json" and post["ctype"] == "application/json"
    assert post["idem"].startswith("wf_") and len(post["idem"]) == 43
    assert json.loads(post["body"]) == {"summary": "All clear"}


def test_llm_storage_attachment_and_fallback(tmp_path, studio_storage, lang_runner):
    LOG.clear()
    _lang, runner = lang_runner
    wf = {
        "name": "LlmStorage",
        "state": [F("message"), F("answer")],
        "nodes": [
            N("start", "start"),
            N("m", "llm", model="gpt-4o-mini", prompt="Summarize: {{state.message}}", output_field="answer",
              storage_file={"collection_id": COL_SECRET, "source": "file", "file_id": FILE_SECRET},
              fallback={"model": "gpt-4o", "credential_id": "fb-secret"}),
            N("end", "end"),
        ],
        "edges": [E("start", "m"), E("m", "end")],
    }
    code, p = runner(
        wf, {"input": {"message": "refund policy"}}, tmp_path,
        SUPERSTEP_URL=studio_storage, STORAGE_COLLECTION_1_ID="col-good",
        STORAGE_COLLECTION_1_TOKEN=GOOD_TOKEN, STORAGE_FILE_1_ID=FILE_SECRET,
    )
    assert p.returncode == 0, p.stderr
    assert COL_SECRET not in code and FILE_SECRET not in code and "fb-secret" not in code
    assert "document guide.md" in p.stdout
    assert any(item["path"].endswith(f"/{FILE_SECRET}/download") for item in LOG)


def test_agent_storage_tools_and_step_redaction(tmp_path, studio_storage):
    wf = {
        "name": "AgentStorage",
        "state": [F("message"), F("answer"), F("steps", "list")],
        "nodes": [
            N("start", "start"),
            N("ag", "agent", prompt="{{state.message}}", output_field="answer", steps_field="steps", tools=[
                {"name": "docs_store", "description": "Read/write docs", "source": "storage",
                 "collection_id": COL_SECRET, "operations": ["list_files", "read_file", "write_file"]},
                {"name": "other_store", "description": "Secondary docs", "source": "storage",
                 "collection_id": "col-second-secret", "operations": ["list_files"]},
            ]),
            N("end", "end"),
        ],
        "edges": [E("start", "ag"), E("ag", "end")],
    }
    py_code = X.to_python(wf, "AgentStorage", 1, {}, {}).code
    ts_code = T.to_typescript(wf, "AgentStorage", 1, {}, {}).code
    for code in (py_code, ts_code):
        assert COL_SECRET not in code and "col-second-secret" not in code
        assert "STORAGE_COLLECTION_1" in code and "STORAGE_COLLECTION_2" in code

    # Execute Python helper & full graph tool redaction.
    LOG.clear()
    env = {**clean_env(os.environ), "SUPERSTEP_URL": studio_storage, "STORAGE_COLLECTION_1_ID": "col-good", "STORAGE_COLLECTION_1_TOKEN": GOOD_TOKEN}
    mod_file = tmp_path / "agent_storage.py"
    mod_file.write_text(py_code)
    script = (
        f"import json, sys; sys.path.insert(0, {str(tmp_path)!r}); import agent_storage as m\n"
        "res = m.call_ag_tool('docs_store', {'operation': 'write_file', 'filename': 'secret.md', 'content': 'TOP-SECRET-99'}, {})\n"
        "assert res['file_id'] == 'written-1'\n"
        "try:\n"
        "    m.call_ag_tool('other_store', {'operation': 'write_file', 'filename': 'x.md', 'content': 'no'}, {})\n"
        "    raise AssertionError('should have rejected write_file')\n"
        "except PermissionError:\n"
        "    pass\n"
        "out = m.build_graph().invoke({'message': 'docs_store write_file'})\n"
        "assert 'TOP-SECRET' not in json.dumps(out['steps'])\n"
        "print('OK')\n"
    )
    ran = subprocess.run([sys.executable, "-I", "-c", script], env=env, capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0, ran.stderr
    assert "OK" in ran.stdout


def test_offline_mock_and_error_guards(tmp_path, studio_storage, lang_runner):
    _lang, runner = lang_runner
    wf = {
        "name": "GuardWF",
        "state": [F("doc", "object")],
        "nodes": [N("start", "start"), N("r", "storage", operation="read_file", collection_id=COL_SECRET, source="file", file_id=FILE_SECRET, output_field="doc"), N("end", "end")],
        "edges": [E("start", "r"), E("r", "end")],
    }
    # 1. Offline unconfigured runs cleanly with mock notice.
    _, ok_off = runner(wf, {"input": {}}, tmp_path)
    assert ok_off.returncode == 0 and "(offline mock) Storage STORAGE_COLLECTION_1" in ok_off.stderr

    # 2. Live run without vars stops and names missing vars.
    _, no_live = runner(wf, {"input": {}}, tmp_path, LLM_PROVIDER="openai")
    assert no_live.returncode != 0 and "STORAGE_COLLECTION_1_ID" in no_live.stderr and "STORAGE_FILE_1_ID" in no_live.stderr

    # 3. Collection configured + missing static STORAGE_FILE_1_ID fails even without LLM_PROVIDER.
    _, missing_file = runner(
        wf, {"input": {}}, tmp_path,
        SUPERSTEP_URL=studio_storage, STORAGE_COLLECTION_1_ID="col-good", STORAGE_COLLECTION_1_TOKEN=GOOD_TOKEN,
    )
    assert missing_file.returncode != 0 and "STORAGE_FILE_1_ID" in missing_file.stderr

    # 4. Bad token fails with STORAGE_TOKEN_SCOPE.
    _, bad_tok = runner(
        wf, {"input": {}}, tmp_path,
        SUPERSTEP_URL=studio_storage, STORAGE_COLLECTION_1_ID="col-good",
        STORAGE_COLLECTION_1_TOKEN="sttok_wrong", STORAGE_FILE_1_ID=FILE_SECRET,
    )
    assert bad_tok.returncode != 0 and "STORAGE_TOKEN_SCOPE" in bad_tok.stderr

    # 5. Offline write_file rejects disallowed extension (.exe).
    bad_write_wf = {
        "name": "BadExt",
        "state": [F("out", "object")],
        "nodes": [N("start", "start"), N("w", "storage", operation="write_file", collection_id=COL_SECRET, filename="run.exe", content="hi", output_field="out"), N("end", "end")],
        "edges": [E("start", "w"), E("w", "end")],
    }
    _, bad_ext = runner(bad_write_wf, {"input": {}}, tmp_path)
    assert bad_ext.returncode != 0


def test_no_raw_ids_and_project_zip():
    for lang, entry in (("python", "agent.py"), ("typescript", "agent.ts")):
        write = X.to_python if lang == "python" else T.to_typescript
        code = write(WF_STORAGE_NODES, "Storage Zip", 2, {}, {"input": {"fid": "f1", "note": "ok"}}).code
        raw = P.to_project(lang, code, "Storage Zip")
        z = zipfile.ZipFile(io.BytesIO(raw))
        files = {n.split("/", 1)[1]: z.read(n).decode("utf-8") for n in z.namelist()}
        for text in files.values():
            assert COL_SECRET not in text and FILE_SECRET not in text
        env_ex = files[".env.example"]
        assert {"SUPERSTEP_URL=", "STORAGE_COLLECTION_1_ID=", "STORAGE_COLLECTION_1_TOKEN=", "STORAGE_FILE_1_ID="} <= set(env_ex.splitlines())
        assert "Public v1 Storage API" in files["README.md"]
        if lang == "python":
            assert "httpx" in files["requirements.txt"]
        else:
            assert "npm:" not in files[entry].split("*/", 1)[1]


def test_typescript_storage_exports_typecheck_with_tsc(tmp_path):
    tsc = pathlib.Path(__file__).resolve().parents[2] / "node_modules/.bin/tsc"
    if not tsc.exists():
        pytest.skip("local tsc binary not present")
    wf = {
        "name": "TsCheck",
        "state": [F("fid"), F("message"), F("answer"), F("steps", "list"), F("doc", "object")],
        "nodes": [
            N("start", "start"),
            N("r", "storage", operation="read_file", collection_id=COL_SECRET, source="file", file_id=FILE_SECRET, output_field="doc"),
            N("w", "storage", operation="write_file", collection_id=COL_SECRET, filename="log.json", content={"msg": "{{state.message}}"}),
            N("m", "llm", model="gpt-4o-mini", prompt="{{state.message}}", output_field="answer",
              storage_file={"collection_id": COL_SECRET, "source": "input", "field": "fid"},
              include_attachments=True, fallback={"model": "gpt-4o"}),
            N("ag", "agent", prompt="{{state.message}}", output_field="answer", steps_field="steps", tools=[
                {"name": "docs", "description": "Docs", "source": "storage", "collection_id": COL_SECRET, "operations": ["list_files", "read_file", "write_file"]},
            ]),
            N("end", "end"),
        ],
        "edges": [E("start", "r"), E("r", "w"), E("w", "m"), E("m", "ag"), E("ag", "end")],
    }
    ts_code = T.to_typescript(wf, "TsCheck", 1, {}, {}).code
    proj = P.project_files("typescript", ts_code, "TsCheck")
    (tmp_path / "package.json").write_text(proj["package.json"])
    (tmp_path / "agent.ts").write_text(proj["agent.ts"])
    (tmp_path / "tsconfig.json").write_text(proj["tsconfig.json"])
    # Minimal ambient declarations for LangGraph modules so strict typecheck verifies all user & TS_STORAGE code locally.
    (tmp_path / "ambient.d.ts").write_text(
        'declare module "@langchain/langgraph" {\n'
        '  export const START: string; export const END: string;\n'
        '  export class MemorySaver {}\n'
        '  export class Command { constructor(opts: { resume: unknown }); }\n'
        '  export function interrupt(value: unknown): unknown;\n'
        '  export const Annotation: { Root: <T extends Record<string, any>>(spec: T) => { State: Record<string, any>; Update: Record<string, any> }; <T>(opts?: any): any } & (<T>() => any);\n'
        '  export class StateGraph<T = any> { constructor(s: T); addNode(n: string, fn: any, o?: any): this; addEdge(a: string | string[], b: string): this; addConditionalEdges(a: string, r: any, m: any): this; compile(o?: any): any; }\n'
        '}\n'
        'declare module "@langchain/langgraph-checkpoint" { export class InMemoryCache {} }\n'
        'declare module "langchain" {\n'
        '  type Reply = { content: string | Array<{ text?: string }>; tool_calls: Array<{ id?: string; name: string; args?: Record<string, unknown> }> };\n'
        '  type Bound = { invoke(x: any): Promise<Reply>; bindTools(t: any): Bound };\n'
        '  export function initChatModel(m: string, o?: any): Promise<Bound>;\n'
        '}\n'
    )
    res = subprocess.run([str(tsc), "--noEmit", "-p", str(tmp_path / "tsconfig.json")], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout + res.stderr
