"""Static Storage file bindings and bounded UTF-8 TXT/CSV reading for workflow LLM steps."""
from __future__ import annotations

import os
from typing import Any, Dict, Iterable, List, Optional

from ..core.errors import AppError
from .issues import Issue

SCOPE = "_storage_scope"
SOURCES = ("file", "input")
ALLOWED_EXTS = {".txt", ".csv"}
ALLOWED_MIMES = {"text/plain", "text/csv", "application/csv", "application/octet-stream"}
CSV_MIMES = {"application/vnd.ms-excel"}


def binding_of(data: Any) -> Any:
    """Return the configured Storage file binding on a node, or None when unset."""
    if not isinstance(data, dict):
        return None
    return data.get("storage_file")


def bindings(wf: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Map LLM node IDs with a Storage file binding to their normalized binding payload."""
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(wf, dict):
        return out
    for node in wf.get("nodes") or ():
        if not isinstance(node, dict) or node.get("type") != "llm":
            continue
        data = node.get("data")
        binding = binding_of(data)
        if binding is None:
            continue
        item = dict(binding) if isinstance(binding, dict) else {"invalid": binding}
        if isinstance(data, dict) and SCOPE in data:
            item[SCOPE] = data[SCOPE]
        if node.get("id"):
            out[str(node["id"])] = item
    return out


def strip_runtime_scope(wf: Dict[str, Any]) -> Dict[str, Any]:
    """Remove internal subgraph scope markers before persisting a workflow."""
    nodes = []
    for node in wf.get("nodes") or ():
        if isinstance(node, dict) and isinstance(node.get("data"), dict) and SCOPE in node["data"]:
            data = {k: v for k, v in node["data"].items() if k != SCOPE}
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


def errors(nid: str, data: Dict[str, Any], schema: List[Dict[str, Any]]) -> List[str]:
    """Validate an LLM node's Storage file configuration against the workflow state schema."""
    binding = binding_of(data)
    if binding is None:
        return []
    if not isinstance(binding, dict):
        return [Issue("STORAGE_FILE_CONFIG_INVALID", node=nid)]
    if not _short_id(binding.get("collection_id")):
        return [Issue("STORAGE_FILE_CONFIG_INVALID", node=nid)]
    source = binding.get("source")
    if source == "file":
        return [] if _short_id(binding.get("file_id")) else [Issue("STORAGE_FILE_CONFIG_INVALID", node=nid)]
    if source != "input":
        return [Issue("STORAGE_FILE_CONFIG_INVALID", node=nid)]
    field = binding.get("field")
    if not _short_id(field, limit=128):
        return [Issue("STORAGE_FILE_CONFIG_INVALID", node=nid)]
    types = {item["name"]: item.get("type", "string") for item in schema if isinstance(item, dict) and "name" in item}
    if not types:
        return []
    if field not in types:
        return [Issue("STORAGE_FILE_FIELD_UNKNOWN", node=nid, field=field)]
    return [] if types[field] == "string" else [Issue("STORAGE_FILE_FIELD_NOT_STRING", node=nid, field=field)]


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
    """Allow only .txt and .csv files with text/CSV/generic octet-stream MIME types."""
    ext = os.path.splitext((name or "").lower())[1]
    if ext not in ALLOWED_EXTS:
        raise AppError("STORAGE_FILE_UNSUPPORTED")
    mime = (content_type or "").partition(";")[0].strip().lower()
    allowed = ALLOWED_MIMES | (CSV_MIMES if ext == ".csv" else set())
    if mime and mime not in allowed:
        raise AppError("STORAGE_FILE_UNSUPPORTED")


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
        "name": doc["name"],
        "type": doc["content_type"],
        "size": doc["size"],
        "text": doc["text"],
    }
