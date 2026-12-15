"""Authenticated, private file collections."""
from tempfile import SpooledTemporaryFile
from urllib.parse import unquote
from fastapi import APIRouter, Depends, Header, Query, Request
from starlette.concurrency import run_in_threadpool
from ...core.errors import AppError
from ...schemas.storage_library import CollectionCreate, GrantUpsert
from ..deps import current_user, storage_runtime_service, storage_service
from ..file_download import file_download

router = APIRouter(prefix="/api/storage/collections", tags=["storage"])


@router.get("")
def list_collections(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                     user=Depends(current_user), svc=Depends(storage_service)):
    return svc.list_collections(user["id"], limit, offset)


@router.post("", status_code=201)
def create_collection(body: CollectionCreate, user=Depends(current_user), svc=Depends(storage_service)):
    return svc.create_collection(user["id"], body.name, body.team_id)


@router.get("/{collection_id}")
def collection(collection_id: str, user=Depends(current_user), svc=Depends(storage_service)):
    return svc.get_collection(user["id"], collection_id)


@router.delete("/{collection_id}")
def delete_collection(collection_id: str, user=Depends(current_user), svc=Depends(storage_service)):
    return svc.delete_collection(user["id"], collection_id)


@router.get("/{collection_id}/files")
def list_files(collection_id: str, q: str = Query("", max_length=255), limit: int = Query(50, ge=1, le=100),
               offset: int = Query(0, ge=0), user=Depends(current_user), svc=Depends(storage_service)):
    return svc.list_files(user["id"], collection_id, q, limit, offset)


@router.post("/{collection_id}/files", status_code=201)
async def upload_file(collection_id: str, request: Request,
                      x_file_name: str = Header(max_length=4096),
                      idempotency_key: str | None = Header(default=None, max_length=128),
                      user=Depends(current_user), svc=Depends(storage_service)):
    """A bounded raw upload. X-File-Name is a percent-encoded UTF-8 basename."""
    await run_in_threadpool(svc.prepare_upload, user["id"], collection_id)
    try:
        name = unquote(x_file_name, errors="strict")
    except UnicodeDecodeError:
        raise AppError("STORAGE_NAME_INVALID") from None
    with SpooledTemporaryFile(max_size=1024 * 1024) as payload:
        async for chunk in request.stream():
            await run_in_threadpool(payload.write, chunk)
        await run_in_threadpool(payload.seek, 0)
        return await run_in_threadpool(svc.upload, user["id"], collection_id, name,
                                       request.headers.get("content-type", ""), payload, idempotency_key)


@router.get("/{collection_id}/files/{file_id}")
def file_detail(collection_id: str, file_id: str, user=Depends(current_user), svc=Depends(storage_service)):
    return svc.get_file(user["id"], collection_id, file_id)


@router.get("/{collection_id}/files/{file_id}/download")
def download_file(collection_id: str, file_id: str, user=Depends(current_user), svc=Depends(storage_service)):
    row, chunks = svc.download(user["id"], collection_id, file_id)
    return file_download(row.name, row.content_type, row.size, chunks)


@router.delete("/{collection_id}/files/{file_id}")
def delete_file(collection_id: str, file_id: str, user=Depends(current_user), svc=Depends(storage_service)):
    return svc.delete_file(user["id"], collection_id, file_id)


@router.get("/{collection_id}/access")
def collection_access(collection_id: str, user=Depends(current_user), svc=Depends(storage_runtime_service)):
    return svc.list_access(user["id"], collection_id)


@router.get("/{collection_id}/access/grants/{workflow_id}")
def collection_grant_status(collection_id: str, workflow_id: str,
                            user=Depends(current_user), svc=Depends(storage_runtime_service)):
    return svc.grant_status(user["id"], collection_id, workflow_id)


@router.put("/{collection_id}/access/grants/{workflow_id}")
def grant_collection(collection_id: str, workflow_id: str, body: GrantUpsert | None = None,
                     user=Depends(current_user), svc=Depends(storage_runtime_service)):
    return svc.grant(user["id"], collection_id, workflow_id, body.permission if body else "read")


@router.delete("/{collection_id}/access/grants/{workflow_id}")
def revoke_collection_grant(collection_id: str, workflow_id: str,
                            user=Depends(current_user), svc=Depends(storage_runtime_service)):
    return svc.revoke_grant(user["id"], collection_id, workflow_id)
