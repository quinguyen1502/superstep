"""Public browser policy and the standalone runtime embedded in Python exports.

Generated files import nothing from Superstep. Tokens, proxy passwords and profile
state are not copied; the runtime reads them from the environment at execution time.
"""
from __future__ import annotations

import re

from .browser_contract import BrowserSettings

_ENV_SAFE = re.compile(r"[^A-Z0-9]+")


def alias_env(alias: str, kind: str) -> str:
    suffix = _ENV_SAFE.sub("_", alias.upper()).strip("_") or "BROWSER"
    return f"SUPERSTEP_BROWSER_{kind}_{suffix}"


def public_policy(raw) -> dict | None:
    """Allowlisted connection policy, or None when the stored settings are not a browser contract.

    Secret fields are not part of BrowserSettings. Proxy credentials and profile cookies are omitted.
    """
    try:
        settings = BrowserSettings.model_validate(raw or {})
    except Exception:
        return None
    proxy = {"mode": settings.proxy.mode, "server": settings.proxy.server, "auth": settings.proxy.auth}
    profile = None if settings.profile is None else {"name": settings.profile.name, "origins": list(settings.profile.origins)}
    return {
        "provider": settings.provider,
        "allowed_origins": list(settings.allowed_origins),
        "proxy": proxy,
        "profile": profile,
        "action_timeout_ms": settings.action_timeout_ms,
        "idle_timeout_s": settings.idle_timeout_s,
        "lifetime_s": settings.lifetime_s,
        "max_actions": settings.max_actions,
        "max_pages": settings.max_pages,
        "require_mutating_approval": settings.require_mutating_approval,
        "allow_evaluate_js": settings.allow_evaluate_js,
        "allow_upload": settings.allow_upload,
        "allow_download": settings.allow_download,
        "download_max_bytes": settings.download_max_bytes,
        "download_allowed_types": list(settings.download_allowed_types),
        "stealth": settings.stealth,
    }


def with_env(alias: str, policy: dict) -> dict:
    """Attach the environment variable names for this alias. Values are never included."""
    return {**policy, "env": {
        "token": alias_env(alias, "TOKEN"),
        "endpoint": alias_env(alias, "ENDPOINT"),
        "proxy_username": alias_env(alias, "PROXY_USERNAME"),
        "proxy_password": alias_env(alias, "PROXY_PASSWORD"),
        "proxy_url": alias_env(alias, "PROXY_URL"),
        "profile": alias_env(alias, "PROFILE"),
    }}


def export_binding(data) -> dict:
    """URL binding copied into the export. Model source has no fallback value."""
    if not isinstance(data, dict):
        return {"source": "model"}
    source = data.get("source") or "model"
    if source not in ("model", "fixed", "state"):
        return {"source": "model"}
    out = {"source": source}
    if source != "model" and isinstance(data.get("value"), str):
        out["value"] = data["value"]
    return out


from .browser_export_py_core import PY_RUNTIME_CORE
from .browser_export_py_live import PY_RUNTIME_LIVE

# Inserted after `BROWSER_POLICY = ...`. Names `render` and `os` come from the exporter header.
# Keep this source free of triple-single-quotes. Regexes use double-quoted raw strings.
PY_RUNTIME = PY_RUNTIME_CORE + PY_RUNTIME_LIVE

compile(PY_RUNTIME, "<browser-export>", "exec")
