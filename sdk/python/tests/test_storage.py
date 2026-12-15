"""Storage v1 sync/async client requests, retries, binary download, and validation."""
import inspect
from uuid import UUID

import httpx
import pytest

from superstep import (
    APIConnectionError,
    AsyncStorageClient,
    ConfigError,
    NotFoundError,
    PermissionDeniedError,
    StorageClient,
)

OPTIONS = {
    "base_url": "https://example.com/studio/",
    "collection_id": "col_123",
    "token": "sttok_example",
}


async def resolved(value):
    return await value if inspect.isawaitable(value) else value


@pytest.fixture(params=[False, True], ids=["sync", "async"])
async def storage(request):
    clients = []

    def create(handler):
        asynchronous = request.param
        http_type = httpx.AsyncClient if asynchronous else httpx.Client
        http = http_type(
            transport=httpx.MockTransport(handler),
            follow_redirects=True,
            auth=("owner", "secret"),
            headers={"X-Workflow-Token": "wft_example"},
            cookies={"session": "owner"},
        )
        client = (AsyncStorageClient if asynchronous else StorageClient)(**OPTIONS, http_client=http)
        clients.append((http, client, asynchronous))
        return client

    yield create
    for http, client, asynchronous in clients:
        await resolved(client.aclose() if asynchronous else client.close())
        assert not http.is_closed
        await resolved(http.aclose() if asynchronous else http.close())


async def test_upload_retries_keep_same_idempotency_key_and_isolated_auth(storage):
    calls = []

    def handle(request):
        assert request.method == "POST"
        assert str(request.url) == "https://example.com/studio/api/v1/storage/collections/col_123/files"
        assert request.headers["Authorization"] == "Bearer sttok_example"
        assert "X-Workflow-Token" not in request.headers and "cookie" not in request.headers
        assert request.headers["X-File-Name"] == "B%C3%A1o%20c%C3%A1o.txt"
        assert request.headers["Content-Type"] == "text/plain"
        calls.append((request.headers["Idempotency-Key"], request.content))
        if len(calls) == 1:
            raise httpx.ReadError("network blip")
        return httpx.Response(201, json={"success": True, "data": {
            "id": "file_1", "name": "Báo cáo.txt", "content_type": "text/plain", "size": 5, "created": 1.0,
        }})

    client = storage(handle)
    uploaded = await resolved(client.upload_file("Báo cáo.txt", "hello", content_type="text/plain"))
    assert uploaded["id"] == "file_1"
    assert len(calls) == 2
    assert calls[0][0] == calls[1][0] and calls[0][1] == b"hello"
    UUID(calls[0][0])


async def test_list_get_download_delete_and_error_unwrapping(storage):
    def handle(request):
        path = request.url.path
        if request.method == "GET" and path.endswith("/files"):
            assert request.url.params["q"] == "notes"
            assert request.url.params["limit"] == "10"
            return httpx.Response(200, json={"success": True, "data": {"items": [], "next_offset": None}})
        if request.method == "GET" and path.endswith("/files/f1"):
            return httpx.Response(200, json={"success": True, "data": {
                "id": "f1", "name": "notes.txt", "content_type": "text/plain", "size": 3, "created": 1.0,
            }})
        if request.method == "GET" and path.endswith("/files/f1/download"):
            return httpx.Response(200, content=b"abc")
        if request.method == "GET" and path.endswith("/files/missing/download"):
            return httpx.Response(404, json={"success": False, "error": {"code": "STORAGE_FILE_NOT_FOUND", "message": "Missing"}})
        if request.method == "DELETE" and path.endswith("/files/f1"):
            return httpx.Response(403, json={"success": False, "error": {"code": "STORAGE_TOKEN_SCOPE", "message": "Denied"}})
        raise AssertionError(f"unexpected {request.method} {request.url}")

    client = storage(handle)
    assert await resolved(client.list_files(q="notes", limit=10)) == {"items": [], "next_offset": None}
    assert (await resolved(client.get_file("f1")))["name"] == "notes.txt"
    assert await resolved(client.download_file("f1")) == b"abc"
    with pytest.raises(NotFoundError) as exc:
        await resolved(client.download_file("missing"))
    assert exc.value.code == "STORAGE_FILE_NOT_FOUND"
    with pytest.raises(PermissionDeniedError) as scope_exc:
        await resolved(client.delete_file("f1"))
    assert scope_exc.value.code == "STORAGE_TOKEN_SCOPE"


async def test_never_follows_redirects(storage):
    def handle(_request):
        return httpx.Response(307, headers={"Location": "https://other.example/steal"})

    client = storage(handle)
    with pytest.raises(APIConnectionError) as exc:
        await resolved(client.list_files())
    assert exc.value.code == "BAD_RESPONSE"


@pytest.mark.parametrize("change", [
    {"base_url": "https://user:pass@example.com"},
    {"base_url": "file:///tmp"},
    {"base_url": "https://example.com/?token=bad"},
    {"collection_id": ".."},
    {"token": ""},
])
def test_invalid_storage_config(change):
    with pytest.raises(ConfigError):
        StorageClient(**{**OPTIONS, **change})
