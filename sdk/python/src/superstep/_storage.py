"""Sync and async clients for the public Storage v1 API."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, TypedDict, Union
from urllib.parse import quote
from uuid import uuid4

import httpx

from ._base import DEFAULT_TIMEOUT, unwrap
from ._errors import APIConnectionError, ConfigError
from ._version import __version__

_RETRY_STATUS = {502, 503, 504}


class StorageFile(TypedDict):
    id: str
    name: str
    content_type: str
    size: int
    created: float


class StorageFileList(TypedDict):
    items: List[StorageFile]
    next_offset: Optional[int]


class StorageDeleteResult(TypedDict):
    ok: bool
    id: str


def _collection_files_url(base_url: str, collection_id: str) -> str:
    try:
        base = httpx.URL(base_url)
    except (httpx.InvalidURL, TypeError) as exc:
        raise ConfigError("Invalid Storage base_url", code="CONFIG_INVALID") from exc
    if base.scheme not in ("http", "https") or not base.host or base.userinfo or base.query or base.fragment:
        raise ConfigError(
            "Storage base_url must be an HTTP(S) URL without credentials, query or fragment",
            code="CONFIG_INVALID",
        )
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", collection_id):
        raise ConfigError("Invalid collection_id", code="CONFIG_INVALID")
    origin = str(base).split("?", 1)[0].split("#", 1)[0].rstrip("/")
    return f"{origin}/api/v1/storage/collections/{collection_id}/files"


def _response_data(response: httpx.Response) -> Any:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    return unwrap(response.status_code, dict(response.headers), payload)


def _download_bytes(response: httpx.Response) -> bytes:
    if 200 <= response.status_code < 300:
        return response.content
    return _response_data(response)


class _StorageConnection:
    def __init__(self, *, base_url: str, collection_id: str, token: str):
        if not token:
            raise ConfigError("Storage clients require an API token", code="CONFIG_MISSING")
        self._url = _collection_files_url(base_url, collection_id)
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": f"superstep-python/{__version__}",
        }

    def _file_url(self, file_id: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", file_id):
            raise ConfigError("Invalid file_id", code="CONFIG_INVALID")
        return f"{self._url}/{quote(file_id, safe='')}"

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        content: Optional[bytes] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> httpx.Request:
        headers = {**self._headers, **(extra_headers or {})}
        return httpx.Request(method, url, params=params, content=content, headers=headers)

    def _upload_request(
        self,
        name: str,
        content: Union[bytes, str],
        *,
        content_type: str = "application/octet-stream",
        idempotency_key: Optional[str] = None,
    ) -> httpx.Request:
        if not name or not name.strip():
            raise ConfigError("File name is required", code="CONFIG_MISSING")
        raw = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        key = idempotency_key if idempotency_key is not None else uuid4().hex
        headers = {
            "X-File-Name": quote(name, safe=""),
            "Idempotency-Key": key,
            "Content-Type": content_type or "application/octet-stream",
        }
        return self._request("POST", self._url, content=raw, extra_headers=headers)


class StorageClient(_StorageConnection):
    """Synchronous client scoped to one Storage collection API token."""

    def __init__(
        self,
        *,
        base_url: str,
        collection_id: str,
        token: str,
        timeout: float = DEFAULT_TIMEOUT,
        http_client: Optional[httpx.Client] = None,
    ):
        super().__init__(base_url=base_url, collection_id=collection_id, token=token)
        self._http = http_client if http_client is not None else httpx.Client(timeout=timeout)
        self._owns_http = http_client is None

    def _send(self, request: httpx.Request, *, binary: bool = False) -> Any:
        for attempt in range(2):
            try:
                response = self._http.send(request, auth=None, follow_redirects=False)
            except (httpx.TransportError, httpx.DecodingError) as exc:
                if attempt:
                    raise APIConnectionError(str(exc) or type(exc).__name__, code="CONNECTION_ERROR") from exc
                continue
            if attempt or response.status_code not in _RETRY_STATUS:
                return _download_bytes(response) if binary else _response_data(response)

    def list_files(self, *, q: str = "", limit: int = 50, offset: int = 0) -> StorageFileList:
        params: Dict[str, Any] = {"limit": limit, "offset": offset}
        if q:
            params["q"] = q
        return self._send(self._request("GET", self._url, params=params))

    def get_file(self, file_id: str) -> StorageFile:
        return self._send(self._request("GET", self._file_url(file_id)))

    def upload_file(
        self,
        name: str,
        content: Union[bytes, str],
        *,
        content_type: str = "application/octet-stream",
        idempotency_key: Optional[str] = None,
    ) -> StorageFile:
        req = self._upload_request(name, content, content_type=content_type, idempotency_key=idempotency_key)
        return self._send(req)

    def download_file(self, file_id: str) -> bytes:
        req = self._request("GET", f"{self._file_url(file_id)}/download", extra_headers={"Accept": "*/*"})
        return self._send(req, binary=True)

    def delete_file(self, file_id: str) -> StorageDeleteResult:
        return self._send(self._request("DELETE", self._file_url(file_id)))

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> StorageClient:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class AsyncStorageClient(_StorageConnection):
    """Asynchronous StorageClient with the same collection token scope."""

    def __init__(
        self,
        *,
        base_url: str,
        collection_id: str,
        token: str,
        timeout: float = DEFAULT_TIMEOUT,
        http_client: Optional[httpx.AsyncClient] = None,
    ):
        super().__init__(base_url=base_url, collection_id=collection_id, token=token)
        self._http = http_client if http_client is not None else httpx.AsyncClient(timeout=timeout)
        self._owns_http = http_client is None

    async def _send(self, request: httpx.Request, *, binary: bool = False) -> Any:
        for attempt in range(2):
            try:
                response = await self._http.send(request, auth=None, follow_redirects=False)
            except (httpx.TransportError, httpx.DecodingError) as exc:
                if attempt:
                    raise APIConnectionError(str(exc) or type(exc).__name__, code="CONNECTION_ERROR") from exc
                continue
            if attempt or response.status_code not in _RETRY_STATUS:
                return _download_bytes(response) if binary else _response_data(response)

    async def list_files(self, *, q: str = "", limit: int = 50, offset: int = 0) -> StorageFileList:
        params: Dict[str, Any] = {"limit": limit, "offset": offset}
        if q:
            params["q"] = q
        return await self._send(self._request("GET", self._url, params=params))

    async def get_file(self, file_id: str) -> StorageFile:
        return await self._send(self._request("GET", self._file_url(file_id)))

    async def upload_file(
        self,
        name: str,
        content: Union[bytes, str],
        *,
        content_type: str = "application/octet-stream",
        idempotency_key: Optional[str] = None,
    ) -> StorageFile:
        req = self._upload_request(name, content, content_type=content_type, idempotency_key=idempotency_key)
        return await self._send(req)

    async def download_file(self, file_id: str) -> bytes:
        req = self._request("GET", f"{self._file_url(file_id)}/download", extra_headers={"Accept": "*/*"})
        return await self._send(req, binary=True)

    async def delete_file(self, file_id: str) -> StorageDeleteResult:
        return await self._send(self._request("DELETE", self._file_url(file_id)))

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> AsyncStorageClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
