"""Static Storage file bindings and bounded UTF-8 text reading/writing for workflow steps."""
from __future__ import annotations

import json
import os
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..core.errors import AppError
from .issues import Issue

SCOPE = "_storage_scope"
SOURCES = ("file", "input")
NODE_OPERATIONS = ("read_file", "write_file", "list_files")
AGENT_OPERATIONS = ("list_files", "read_file", "write_file")
ALLOWED_EXTS = {".txt", ".csv", ".md", ".json"}
ALLOWED_MIMES = {
    "text/plain",
    "text/csv",
    "application/csv",
    "text/markdown",
    "text/x-markdown",
    "application/json",
    "text/json",
    "application/octet-stream",
}
CSV_MIMES = {"application/vnd.ms-excel"}
DEFAULT_MIMES = {
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".md": "text/markdown",
    ".json": "application/json",
}


def binding_of(data: Any) -> Any:
    """Return the configured Storage file binding on an LLM node, or None when unset."""
    if not isinstance(data, dict):
        return None
    return data.get("storage_file")


def has_storage_use(node: Any) -> bool:
    """Return True when a node or subgraph child uses private Storage at run time."""
    if not isinstance(node, dict):
        return False
    ntype, data = node.get("type"), node.get("data") or {}
    if not isinstance(data, dict):
        return False
    if ntype == "llm" and binding_of(data) is not None:
        return True
    if ntype == "storage":
        return True
    if ntype in {"agent", "agent_tool"}:
        return any(isinstance(t, dict) and t.get("source") == "storage" for t in data.get("tools") or ())
    return False


def bindings(wf: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Map workflow node/tool keys with Storage access to normalized binding dictionaries."""
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(wf, dict):
        return out
    for node in wf.get("nodes") or ():
        if not isinstance(node, dict) or not node.get("id"):
            continue
        nid, ntype, data = str(node["id"]), node.get("type"), node.get("data")
        if not isinstance(data, dict):
            continue
        if ntype == "llm":
            binding = binding_of(data)
            if binding is None:
                continue
            item = dict(binding) if isinstance(binding, dict) else {"invalid": binding}
            if SCOPE in data:
                item[SCOPE] = data[SCOPE]
            out[nid] = item
        elif ntype == "storage":
            item = {k: v for k, v in data.items() if k != "label"}
            out[nid] = item
        elif ntype == "agent":
            for idx, tool in enumerate(data.get("tools") or ()):
                if isinstance(tool, dict) and tool.get("source") == "storage":
                    item = dict(tool)
                    if SCOPE in data:
                        item[SCOPE] = data[SCOPE]
                    out[f"{nid}#tool#{idx}"] = item
    return out


def strip_runtime_scope(wf: Dict[str, Any]) -> Dict[str, Any]:
    """Remove internal subgraph scope markers before persisting a workflow."""
    nodes = []
    for node in wf.get("nodes") or ():
        if isinstance(node, dict) and isinstance(node.get("data"), dict):
            data = {k: v for k, v in node["data"].items() if k != SCOPE}
            if isinstance(data.get("tools"), list):
                data["tools"] = [
                    {k: v for k, v in tool.items() if k != SCOPE} if isinstance(tool, dict) else tool
                    for tool in data["tools"]
                ]
            nodes.append({**node, "data": data})
        else:
            nodes.append(node)
    return {**wf, "nodes": nodes}


def _short_id(value: Any, limit: int = 100) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value.strip()) <= limit


def valid_binding(binding: Any) -> bool:
    if not isinstance(binding, dict):
        return False
    if not _short_id(binding.get("collection_id")):
        return False
    source = binding.get("source")
    if source == "file":
        return _short_id(binding.get("file_id"))
    if source == "input":
        return _short_id(binding.get("field"), limit=128)
    return False


def _read_binding_errors(nid: str, binding: Any, schema: List[Dict[str, Any]], *, invalid_code: str) -> List[str]:
    if not isinstance(binding, dict) or not _short_id(binding.get("collection_id")):
        return [Issue(invalid_code, node=nid)]
    source = binding.get("source")
    if source == "file":
        return [] if _short_id(binding.get("file_id")) else [Issue(invalid_code, node=nid)]
    if source != "input":
        return [Issue(invalid_code, node=nid)]
    field = binding.get("field")
    if not _short_id(field, limit=128):
        return [Issue(invalid_code, node=nid)]
    types = {item["name"]: item.get("type", "string") for item in schema if isinstance(item, dict) and "name" in item}
    if not types:
        return []
    if field not in types:
        return [Issue("STORAGE_FILE_FIELD_UNKNOWN", node=nid, field=field)]
    return [] if types[field] == "string" else [Issue("STORAGE_FILE_FIELD_NOT_STRING", node=nid, field=field)]


def errors(nid: str, data: Dict[str, Any], schema: List[Dict[str, Any]]) -> List[str]:
    """Validate an LLM node's Storage file configuration against the workflow state schema."""
    binding = binding_of(data)
    if binding is None:
        return []
    return _read_binding_errors(nid, binding, schema, invalid_code="STORAGE_FILE_CONFIG_INVALID")


def node_errors(nid: str, data: Dict[str, Any], schema: List[Dict[str, Any]]) -> List[str]:
    """Validate a dedicated Storage canvas node against workflow configuration and state schema."""
    if not _short_id(data.get("collection_id")):
        return [Issue("STORAGE_NODE_CONFIG_INVALID", node=nid)]
    operation = data.get("operation", "read_file")
    if operation not in NODE_OPERATIONS:
        return [Issue("STORAGE_NODE_CONFIG_INVALID", node=nid)]
    if operation == "read_file":
        return _read_binding_errors(nid, data, schema, invalid_code="STORAGE_NODE_CONFIG_INVALID")
    if operation == "write_file":
        filename = data.get("filename")
        if not isinstance(filename, str) or not filename.strip():
            return [Issue("STORAGE_NODE_CONFIG_INVALID", node=nid)]
        return []
    limit = data.get("limit", 20)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        return [Issue("STORAGE_NODE_CONFIG_INVALID", node=nid)]
    return []


def valid_agent_tool(tool: Any) -> bool:
    """Validate an Agent node's Storage tool configuration."""
    if not isinstance(tool, dict) or not _short_id(tool.get("collection_id")):
        return False
    ops = tool.get("operations")
    return (
        isinstance(ops, list)
        and bool(ops)
        and all(op in AGENT_OPERATIONS for op in ops)
        and len(set(ops)) == len(ops)
    )


def agent_parameters(tool: Dict[str, Any]) -> Dict[str, Any]:
    """Return the JSON Schema exposed to Agent models for a Storage tool."""
    raw = tool.get("operations")
    ops = [op for op in raw if op in AGENT_OPERATIONS] if isinstance(raw, list) and raw else ["list_files", "read_file"]
    props: Dict[str, Any] = {
        "operation": {"type": "string", "enum": ops, "description": "Storage operation to execute"},
    }
    if "list_files" in ops:
        props["query"] = {"type": "string", "description": "Optional filename search substring"}
        props["limit"] = {"type": "integer", "description": "Maximum number of files to return (1-50)"}
    if "read_file" in ops:
        props["file_id"] = {"type": "string", "description": "Storage file ID to read"}
    if "write_file" in ops:
        props["filename"] = {"type": "string", "description": "Basename ending in .txt, .csv, .md, or .json"}
        props["content"] = {"type": "string", "description": "UTF-8 file content to save"}
    return {"type": "object", "properties": props, "required": ["operation"]}


def agent_query(tool: Dict[str, Any], args: Any, scope: Optional[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build a runtime `(binding, arguments)` pair from an Agent tool call."""
    if not isinstance(args, dict):
        raise AppError("BAD_REQUEST")
    ops = [op for op in (tool.get("operations") or ()) if op in AGENT_OPERATIONS]
    operation = args.get("operation")
    if not isinstance(operation, str) or operation not in ops:
        raise AppError("STORAGE_GRANT_DENIED")
    binding: Dict[str, Any] = {
        "collection_id": tool.get("collection_id"),
        "operation": operation,
        "source": "file",
        **({SCOPE: scope} if scope else {}),
    }
    if operation == "list_files":
        arguments = {"query": args.get("query") or "", "limit": args.get("limit", 20)}
    elif operation == "read_file":
        arguments = {"file_id": args.get("file_id") or ""}
    else:
        arguments = {"filename": args.get("filename") or "", "content": args.get("content")}
    return binding, arguments


def resolve_file_id(binding: Any, state: Dict[str, Any]) -> str:
    """Resolve the Storage file ID from a static selection or a workflow state string field."""
    if not isinstance(binding, dict):
        raise AppError("STORAGE_FILE_NOT_FOUND")
    source = binding.get("source")
    if source == "file":
        file_id = binding.get("file_id")
        if isinstance(file_id, str) and file_id.strip():
            return file_id.strip()
        raise AppError("STORAGE_FILE_NOT_FOUND")
    if source == "input":
        field = str(binding.get("field") or "")
        raw = state.get(field) if field else None
        if not isinstance(raw, str):
            raise AppError("STORAGE_FILE_INPUT_MISSING", field=field or "file_id")
        value = raw.strip()
        if not value or len(value) > 128 or any(ch.isspace() for ch in value) or "/" in value or "\\" in value:
            raise AppError("STORAGE_FILE_INPUT_MISSING", field=field or "file_id")
        return value
    raise AppError("STORAGE_FILE_NOT_FOUND")


def check_supported_meta(name: str, content_type: str) -> None:
    """Allow only .txt, .csv, .md, and .json files with compatible text/CSV/JSON MIME types."""
    ext = os.path.splitext((name or "").lower())[1]
    if ext not in ALLOWED_EXTS:
        raise AppError("STORAGE_FILE_UNSUPPORTED")
    mime = (content_type or "").partition(";")[0].strip().lower()
    allowed = ALLOWED_MIMES | (CSV_MIMES if ext == ".csv" else set())
    if mime and mime not in allowed:
        raise AppError("STORAGE_FILE_UNSUPPORTED")


def check_supported_write_name(name: str) -> Tuple[str, str]:
    """Validate a Storage write basename and return `(clean_name, content_type)`."""
    clean = (name or "").strip()
    if (
        not clean
        or len(clean) > 255
        or clean in (".", "..")
        or "/" in clean
        or "\\" in clean
        or any(unicodedata.category(ch) == "Cc" for ch in clean)
    ):
        raise AppError("STORAGE_NAME_INVALID")
    ext = os.path.splitext(clean.lower())[1]
    mime = DEFAULT_MIMES.get(ext)
    if mime is None:
        raise AppError("STORAGE_FILE_UNSUPPORTED")
    return clean, mime


def encode_bounded_text(name: str, content: Any, max_bytes: int) -> Tuple[str, str, bytes]:
    """Validate and encode UTF-8 text/JSON content within `max_bytes` for workflow Storage writes."""
    clean_name, mime = check_supported_write_name(name)
    if isinstance(content, (dict, list)) and mime == "application/json":
        text = json.dumps(content, ensure_ascii=False, indent=2)
    elif isinstance(content, str):
        text = content
    elif content is None:
        raise AppError("BAD_REQUEST")
    else:
        raise AppError("BAD_REQUEST")
    if "\x00" in text:
        raise AppError("STORAGE_FILE_UNSUPPORTED")
    raw = text.encode("utf-8")
    if len(raw) > max_bytes:
        raise AppError("STORAGE_FILE_TOO_LARGE", max_kb=max(1, max_bytes // 1024))
    return clean_name, mime, raw


def decode_bounded_text(name: str, content_type: str, chunks: Iterable[bytes], max_bytes: int) -> str:
    """Read up to `max_bytes` from `chunks` and decode strict UTF-8 text without NUL bytes."""
    check_supported_meta(name, content_type)
    buf = bytearray()
    for chunk in chunks:
        if not chunk:
            continue
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise AppError("STORAGE_FILE_TOO_LARGE", max_kb=max(1, max_bytes // 1024))
    if b"\x00" in buf:
        raise AppError("STORAGE_FILE_UNSUPPORTED")
    try:
        return bytes(buf).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AppError("STORAGE_FILE_UNSUPPORTED") from None


def as_attachment_record(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a transient Storage file payload into the LLM attachment record shape."""
    return {
        "kind": "text",
        "name": str(doc["name"]),
        "content_type": str(doc["content_type"]),
        "text": str(doc["text"]),
    }
