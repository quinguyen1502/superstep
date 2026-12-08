"""Streamable HTTP MCP server for Studio authoring, validation, datasets, and testing."""
from __future__ import annotations

from contextlib import asynccontextmanager
from contextvars import ContextVar
import json
from starlette.requests import Request
from starlette.responses import JSONResponse
import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from ..core.errors import AppError
from ..core.logging import get_logger
from ..engine.studio_mcp_schemas import TOOLS
from . import deps
from .routes.oauth import public_origin

PATH = "/mcp/studio"
_log = get_logger("studio-mcp")
_CTX: ContextVar[tuple[str, set[str]] | None] = ContextVar("studio_mcp_context", default=None)


def _resource_metadata_url(request: Request) -> str:
    base = public_origin(request).rstrip("/")
    return f"{base}/.well-known/oauth-protected-resource{PATH}" if base else f"/.well-known/oauth-protected-resource{PATH}"


def _unauthorized(request: Request, code: str, message: str) -> JSONResponse:
    challenge = f'Bearer resource_metadata="{_resource_metadata_url(request)}", scope="studio:read studio:write"'
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=401,
        headers={"WWW-Authenticate": challenge},
    )


def _authenticate(request: Request) -> tuple[str, set[str]]:
    auth = request.headers.get("authorization") or ""
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AppError("AUTH_REQUIRED")
    secret = token.strip()
    if secret.startswith("pat_"):
        user = deps._auth().current(secret)
        return user["id"], {"studio:read", "studio:write"}
    if secret.startswith("oat_"):
        user, scopes = deps.oauth_service().authenticate(secret)
        return user["id"], scopes
    raise AppError("AUTH_TOKEN_INVALID")


def build_server() -> Server:
    server = Server("superstep-studio")

    @server.list_tools()
    async def handle_list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name=spec["name"],
                description=spec["description"],
                inputSchema=spec["input_schema"],
                annotations=types.ToolAnnotations(
                    readOnlyHint=bool(spec["read_only"]),
                    destructiveHint=False,
                    idempotentHint=bool(spec["read_only"]),
                ),
            )
            for spec in TOOLS
        ]

    @server.call_tool()
    async def handle_call_tool(name: str, arguments: dict | None):
        ctx = _CTX.get()
        if ctx is None:
            raise AppError("AUTH_REQUIRED")
        uid, scopes = ctx
        try:
            result = deps.studio_mcp_service().call_tool(uid, scopes, name, arguments)
            return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, default=str))]
        except AppError as exc:
            err = {"error": {"code": exc.code, "message": exc.message, **({"details": exc.details} if exc.details else {})}}
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=json.dumps(err, ensure_ascii=False))],
                isError=True,
            )
        except Exception:
            _log.exception("Studio MCP tool %s failed", name)
            err = {"error": {"code": "INTERNAL_ERROR", "message": "Tool execution failed"}}
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=json.dumps(err, ensure_ascii=False))],
                isError=True,
            )

    return server


class StudioMcpApp:
    """Stateless Streamable HTTP ASGI endpoint mounted at /mcp/studio."""

    def __init__(self) -> None:
        self.server = build_server()
        self.manager: StreamableHTTPSessionManager | None = None

    @asynccontextmanager
    async def running(self):
        """Create one session manager per lifespan (SDK `.run()` works once per manager)."""
        self.manager = StreamableHTTPSessionManager(app=self.server, json_response=True, stateless=True)
        try:
            async with self.manager.run():
                yield
        finally:
            self.manager = None

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return
        request = Request(scope, receive)
        try:
            uid, scopes = _authenticate(request)
        except AppError as exc:
            response = _unauthorized(request, exc.code, exc.message)
            await response(scope, receive, send)
            return
        token = _CTX.set((uid, scopes))
        try:
            if self.manager is None:
                async with self.running():
                    await self.manager.handle_request(scope, receive, send)
                return
            await self.manager.handle_request(scope, receive, send)
        finally:
            _CTX.reset(token)
