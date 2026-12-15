"""Export a workflow as a runnable LangGraph project (a zip) for `langgraph dev` and LangSmith Studio.

`to_project` wraps the single file of an exporter (`python_export` / `typescript_export`) with what the LangGraph
CLI needs: `langgraph.json` naming the graph, the dependencies (`pyproject.toml` + `requirements.txt`, or
`package.json`), `.env.example` with the environment variables the code reads, and a README. The code file is the
plain export plus one line that builds the module-level `graph` the Agent Server loads; the server brings its own
checkpointer, so the graph is compiled without one. Like the exporters, the output is a pure function of its input.
"""
from __future__ import annotations
import ast, io, json, re, sys, zipfile
from typing import Dict, List
from .export_common import slug

LANGGRAPH_PY = "langgraph>=1.0"
LANGGRAPH_JS = "^1.0.0"
# The guard that runs the TypeScript example on import (Deno sets import.meta.main; Node does not, so it would run
# while the Agent Server loads the graph). In the project the example runs only through `npm run example`.
TS_MAIN = "if ((import.meta as { main?: boolean }).main !== false) await main();"
TS_MAIN_PROJECT = 'if (env("RUN_EXAMPLE") === "1") await main();'
NPM_SPEC = re.compile(r"""(["'])npm:((?:@[\w.-]+/)?[\w.-]+)(?:@([^"']+))?\1""")
PY_ENV = re.compile(r"""os\.(?:environ\.get|getenv)\(\s*["'](\w+)["']|os\.environ\[\s*["'](\w+)["']\s*\]""")
TS_ENV = re.compile(r"""\benv\(\s*["'](\w+)["']\s*\)|process\.env\.(\w+)""")
BROWSER_ENV = re.compile(r"SUPERSTEP_BROWSER_[A-Z0-9_]+")
# Numbered slots are built by concatenation, so the literal scanner cannot see them. The export lists the
# assigned names in a comment; this picks those names up for .env.example.
EXPORT_ENV = re.compile(
    r"\b((?:LLM_CRED|MANAGED)_\d+|APPROVAL_[A-Z0-9]+)_(?:PROVIDER|API_KEY|BASE_URL|SETTINGS|SECRETS|WEBHOOK_URL|BOT_TOKEN|CHAT_ID)\b|\bSTORAGE_COLLECTION_\d+_(?:ID|TOKEN)\b|\bSTORAGE_FILE_\d+_ID\b")
# Keys a real model needs when LLM_PROVIDER is set, and LangSmith tracing (read by LangGraph itself).
MODEL_ENV = ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY"]
TRACING_ENV = ["LANGSMITH_API_KEY", "LANGSMITH_TRACING", "LANGSMITH_PROJECT"]


def _env_vars(code: str, pattern: re.Pattern) -> List[str]:
    seen: Dict[str, None] = {}
    for m in pattern.finditer(code): seen[next(g for g in m.groups() if g)] = None
    for name in BROWSER_ENV.findall(code): seen.setdefault(name, None)
    for m in EXPORT_ENV.finditer(code): seen.setdefault(m.group(0), None)
    return list(seen)


def _env_example(found: List[str], uses_model: bool) -> str:
    lines = ["# Copy to .env and fill in. `langgraph dev` loads .env (see langgraph.json).", ""]
    if found: lines += ["# Read by the graph"] + [f"{k}=" for k in found] + [""]
    if uses_model:
        lines += ["# LLM nodes use an offline mock until LLM_PROVIDER is set (for example openai); then set its key"]
        lines += [f"# {k}=" for k in MODEL_ENV if k not in found] + [""]
    lines += ["# Optional: send traces to LangSmith"] + [f"# {k}=" for k in TRACING_ENV] + [""]
    return "\n".join(lines)


def _py_requirements(code: str) -> List[str]:
    """Third-party top-level imports of the file (Code nodes may add some), LangGraph first."""
    mods: Dict[str, None] = {}
    for node in ast.parse(code).body:
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
        for n in names:
            top = n.split(".")[0]
            if top not in sys.stdlib_module_names and top != "__future__": mods[top] = None
    mods.pop("langgraph", None)
    return [LANGGRAPH_PY] + sorted(mods)


def _readme(title: str, graph_id: str, file: str, python: bool, code: str = "") -> str:
    install = ['pip install -U "langgraph-cli[inmem]"', "pip install -r requirements.txt"] if python else ["npm install"]
    dev = "langgraph dev" if python else "npm run dev"
    example = f"python {file}" if python else "npm run example"
    return "\n".join([
        f"# {title}", "",
        "A LangGraph project exported from Superstep. It runs on the LangGraph Agent Server with `langgraph dev`",
        "and opens in LangSmith Studio.", "",
        "## Run", "", "```bash", *install, "cp .env.example .env", dev, "```", "",
        "The server listens on http://localhost:2024 and prints a LangSmith Studio link",
        "(https://smith.langchain.com/studio/?baseUrl=http://localhost:2024). Opening Studio needs a free LangSmith",
        "account; the local server and its API do not.", "",
        f"The graph is registered as `{graph_id}` in `langgraph.json`; it is the `graph` variable at the end of `{file}`.",
        "", "## Run the example without a server", "", "```bash", example, "```", "",
        "## Files", "",
        f"- `{file}`: the workflow as code (state, one function per node, the graph).",
        "- `langgraph.json`: the LangGraph CLI configuration.",
        "- " + ("`requirements.txt`, `pyproject.toml`" if python else "`package.json`, `tsconfig.json`") + ": dependencies.",
        "- `.env.example`: the environment variables the graph reads.", "",
        "## Notes", "",
        "- LLM nodes use an offline mock model unless `LLM_PROVIDER` is set.",
        "- Credentials stay in the environment. A node with its own model credential uses `LLM_CRED_<n>` when that",
        "  slot's provider is set, and `LLM_PROVIDER` when it is not. The credential id is never written.",
        "- Retriever nodes call your Superstep server. MCP nodes call Streamable HTTP. Send email uses the SMTP",
        "  environment variables. Each one names the missing variable when `LLM_PROVIDER` is set and it is not configured.",
        "- Managed connections read `MANAGED_<n>_SETTINGS` and `MANAGED_<n>_SECRETS`. A step with no adapter is still a",
        "  placeholder that raises. Studio secrets are never included.",
        "- Human-in-the-loop nodes use `interrupt()`: in Studio, resume the paused thread with the answer. A channel,",
        "  a deadline or AI review is included: suggest mode still asks a person, and auto mode may approve or reject.",
        *(["- Storage steps call Superstep's Public v1 Storage API (`/api/v1/storage/collections/<id>/files`). Set",
           "  `SUPERSTEP_URL`, `STORAGE_COLLECTION_<n>_ID`, `STORAGE_COLLECTION_<n>_TOKEN` (a scoped `sttok_` Storage API",
           "  token), and any `STORAGE_FILE_<m>_ID` names in `.env`. Without configuration, offline runs return a mock",
           "  result and live runs (`LLM_PROVIDER` set) raise an error naming the missing variables."]
          if "STORAGE_RUN_ID" in code else []),
        *(["- Browser steps use the embedded helper (`browser_call` or `browserCall`). The default driver is `memory`:",
           "  stdlib HTTP against the origin whitelist. Set `SUPERSTEP_BROWSER_DRIVER=playwright` for local Chromium",
           "  (Python: `pip install playwright`, then install the browser; TypeScript: `npm install playwright`)",
           "  or `browserless`, and fill the empty",
           "  `SUPERSTEP_BROWSER_ENDPOINT_*` / `SUPERSTEP_BROWSER_TOKEN_*` names from `.env.example`.",
           "  In the Python and TypeScript exports, Playwright and Browserless keep one page until idle, lifetime,",
           "  or process exit; click, fill, and evaluate run on that page, and every redirect must stay on the",
           "  whitelist. The memory driver stays static HTTP and does not follow redirects.",
           "- Upload and download are refused outside Studio. Evaluate runs only when the connection allows it; the",
           "  memory driver accepts only `document.title` and `document.body.innerText`.",
           "- `SUPERSTEP_BROWSER_FAULT` is a one-shot test hook (`lost` or `unknown`). Leave it empty. Lost and unknown",
           "  outcomes are not retried. Same-session commands run one at a time. Mutating approval uses `interrupt()`."]
          if ("def browser_call(" in code or "function browserCall(" in code) else []),
        ""])


def _python(code: str, title: str, graph_id: str) -> Dict[str, str]:
    file = "agent.py"
    body = code.rstrip("\n") + "\n\n\n# The graph the LangGraph Agent Server (langgraph dev, LangSmith Studio) loads, see langgraph.json.\n" \
        "# The server adds its own checkpointer, so none is given here.\ngraph = build_graph()\n"
    reqs = _py_requirements(code)
    if "def setup_datasets(" in code:
        versions = {"pydantic": "pydantic>=2", "sqlalchemy": "sqlalchemy>=2"}
        reqs = [versions.get(req, req) for req in reqs] + ["psycopg[binary]>=3.2"]
        body = body.replace("\ngraph = build_graph()\n",
                            '\nif __name__ != "__main__":\n    setup_datasets(create=False)\ngraph = build_graph()\n', 1)
    deps = ",\n".join(f'    "{r}"' for r in reqs)
    pyproject = (f'[project]\nname = "{graph_id.replace("_", "-")}"\nversion = "0.1.0"\n'
                 f'description = "{title} (exported from Superstep)"\nrequires-python = ">=3.10"\n'
                 f"dependencies = [\n{deps},\n]\n\n[build-system]\nrequires = [\"setuptools>=61\"]\n"
                 f'build-backend = "setuptools.build_meta"\n\n[tool.setuptools]\npy-modules = ["agent"]\n')
    config = {"$schema": "https://langgra.ph/schema.json", "dependencies": ["."], "graphs": {graph_id: f"./{file}:graph"},
              "env": ".env", "python_version": "3.11"}
    return {file: body, "langgraph.json": json.dumps(config, indent=2) + "\n", "pyproject.toml": pyproject,
            "requirements.txt": "\n".join(reqs) + "\n# for a real model (LLM_PROVIDER): langchain and a provider, e.g. langchain-openai\n",
            ".env.example": _env_example(_env_vars(code, PY_ENV), "call_llm(" in code),
            "README.md": _readme(title, graph_id, file, True, code)}


def _typescript(code: str, title: str, graph_id: str) -> Dict[str, str]:
    file = "agent.ts"
    deps: Dict[str, str] = {"@langchain/langgraph": LANGGRAPH_JS, "@langchain/core": "^1.0.0"}
    def plain(m: re.Match) -> str:
        deps.setdefault(m.group(2), m.group(3) or "*")
        return f"{m.group(1)}{m.group(2)}{m.group(1)}"
    body = NPM_SPEC.sub(plain, code)
    standalone = "function setupDatasets(" in body
    run = TS_MAIN_PROJECT
    if standalone:
        run = ('const datasetSetupFromCli = datasetIsMain() && datasetSetupRequested();\n'
               'if (datasetSetupFromCli || env("RUN_EXAMPLE") === "1") await main();')
    body = body.replace(TS_MAIN, run).rstrip("\n") + \
        "\n\n// The graph the LangGraph Agent Server (langgraph dev, LangSmith Studio) loads, see langgraph.json.\n" \
        "// The server adds its own checkpointer, so none is given here.\n"
    if standalone:
        body += "if (!datasetSetupFromCli) await setupDatasets(false);\n"
    body += "export const graph = buildGraph();\n"
    pkg = {"name": graph_id.replace("_", "-"), "version": "0.1.0", "private": True, "type": "module",
           "description": f"{title} (exported from Superstep)",
           "scripts": {"dev": "langgraphjs dev", "example": ("NODE_OPTIONS=--experimental-sqlite " if standalone else "") + f"RUN_EXAMPLE=1 tsx {file}"},
           "dependencies": dict(sorted(deps.items())),
           "devDependencies": {"@langchain/langgraph-cli": "^1.0.0", "tsx": "^4.19.0", "typescript": "^5.6.0"},
           "engines": {"node": ">=22.13" if standalone else ">=20"}}
    tsconfig = {"compilerOptions": {"target": "ES2022", "module": "NodeNext", "moduleResolution": "NodeNext",
                                    "strict": True, "skipLibCheck": True, "allowImportingTsExtensions": True, "noEmit": True}}
    config = {"$schema": "https://langgra.ph/schema.json", "node_version": "22" if standalone else "20", "dependencies": ["."],
              "graphs": {graph_id: f"./{file}:graph"}, "env": ".env"}
    return {file: body, "langgraph.json": json.dumps(config, indent=2) + "\n", "package.json": json.dumps(pkg, indent=2) + "\n",
            "tsconfig.json": json.dumps(tsconfig, indent=2) + "\n",
            ".env.example": _env_example(_env_vars(code, TS_ENV), "callLlm(" in code),
            "README.md": _readme(title, graph_id, file, False, code)}


def project_files(language: str, code: str, title: str) -> Dict[str, str]:
    """The project's files (path -> text) for an exported `code` file in `language` ("python" or "typescript")."""
    graph_id = slug(title, "workflow")
    return (_python if language == "python" else _typescript)(code, title, graph_id)


def to_project(language: str, code: str, title: str, datasets: dict | None = None,
               backends: dict[str, str] | None = None, snapshots: dict | None = None) -> bytes:
    """The project as a zip with one top-level folder; fixed timestamps keep the bytes reproducible."""
    root = slug(title, "workflow").replace("_", "-")
    buf = io.BytesIO()
    files = project_files(language, code, title)
    if datasets:
        files["datasets.json"] = json.dumps(datasets, ensure_ascii=False, indent=2) + "\n"
        settings = ["BACKEND", "API_URL", "API_TOKEN", "ID", "SQLITE_PATH", "POSTGRES_DSN"]
        chosen = backends or {}
        files[".env.example"] += "\n# Dataset bindings (see datasets.json)\n" + "".join(
            f"{binding['name']}_{setting}={chosen.get(binding['name'], '') if setting == 'BACKEND' else ''}\n"
            for binding in datasets["bindings"] for setting in settings
        )
        files["README.md"] += (
            "\n## Dataset bindings\n\n"
            "See `datasets.json` for the columns and operations required by each binding. For a connected binding, set `BACKEND` to "
            "`superstep`, `API_URL` to the server base URL, `ID` to the destination dataset, and `API_TOKEN` "
            "to a scoped Dataset token with the required permissions. Keep all deployment values in the environment. "
            "The generated graph reads each backend from the environment, so the same export can switch backends without being regenerated. "
            "Dataset writes affect the configured destination. Use a separate dataset when running examples.\n"
        )
        files["README.md"] += (
            "\nRun `--setup-datasets` again after upgrading a standalone export so it can initialize any new storage columns. "
            "Setup preserves existing rows and checks the binding schema.\n"
        )
        if any(column.get("formula") for binding in datasets["bindings"] for column in binding["columns"]):
            files["README.md"] += (
                "\nFormula results are read-only. Map writes to the input columns. A connected target must match the exported "
                "Formula definitions. Standalone setup recomputes Formula results for newly imported snapshot rows.\n"
            )
        if any(column.get("relation") for binding in datasets["bindings"] for column in binding["columns"]):
            files["README.md"] += (
                "\nRelation columns list their target binding in `datasets.json`. Configure both bindings against the "
                "same Superstep URL or with the same standalone SQLite file or PostgreSQL DSN. Connected writes require "
                "a read token on each linked target; keep all tokens in environment variables. Snapshots are independent "
                "selections. Restore the target rows from a selected snapshot or populate the destination with matching "
                "row IDs before importing the source. Missing target IDs abort the import transaction.\n"
            )
        if snapshots:
            files["dataset-snapshots.json"] = json.dumps(snapshots, ensure_ascii=False, indent=2) + "\n"
            files["README.md"] += (
                "\n`dataset-snapshots.json` contains row data for the bindings selected at export. "
                "`--setup-datasets` imports a snapshot row only when its id is not already stored. "
                "Existing rows are left unchanged, and a snapshot whose schema does not match the binding is rejected.\n"
            )
        if language == "python":
            files["README.md"] += (
                "\nFor local SQLite, choose `BACKEND=sqlite` and set `SQLITE_PATH` to the database file. "
                "For PostgreSQL, choose `BACKEND=postgresql` and set `POSTGRES_DSN` to the database URL. "
                "Set `ID` to a stable dataset name within that database. Run `python agent.py --setup-datasets` "
                "with those variables exported before running the workflow. Repeating setup keeps existing rows. "
                "Each binding can use a different backend.\n"
            )
        else:
            files["README.md"] += (
                "\nFor local SQLite, choose `BACKEND=sqlite` and set `SQLITE_PATH` to the database file. "
                "For PostgreSQL, choose `BACKEND=postgresql` and set `POSTGRES_DSN` to the database URL. "
                "Set `ID` to a stable dataset name within that database. SQLite uses the built-in `node:sqlite` module, "
                "which needs Node.js 22.13 or newer (Node.js 22.5 through 22.12 also need `--experimental-sqlite`). "
                "PostgreSQL uses the `pg` package. Deno 2.2 or newer can run the same file. "
                "Run `deno run --allow-env --allow-read --allow-write --allow-net --allow-sys=homedir agent.ts --setup-datasets` "
                "or `npx tsx agent.ts --setup-datasets` with those variables exported before running the workflow. "
                "Repeating setup keeps existing rows. Bindings without a Relation can use different backends.\n"
            )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, text in sorted(files.items()):
            info = zipfile.ZipInfo(f"{root}/{path}", date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            z.writestr(info, text, zipfile.ZIP_DEFLATED)
    return buf.getvalue()
