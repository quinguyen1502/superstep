"""Storage public share link management and anonymous read-only public endpoints."""
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request

from ...core.client_ip import client_ip
from ...core.errors import AppError
from ...schemas.storage_shares import StorageShareCreate, StorageShareFilesQuery, StorageSharePagination
from ...services.storage_shares import PublicStorageRead, StorageShareService
from ..dataset_share_http import PUBLIC_STORAGE_VIEW, STORAGE_SHARE_HEADER
from ..deps import current_user, storage_share_service
from ..file_download import file_download

router = APIRouter(prefix="/api/storage/collections/{collection_id}/shares", tags=["storage"])
public_router = APIRouter(prefix=PUBLIC_STORAGE_VIEW, tags=["public storage view"])
Service = Annotated[StorageShareService, Depends(storage_share_service)]
User = Annotated[dict, Depends(current_user)]


@router.get("")
def list_shares(
    collection_id: str,
    page: Annotated[StorageSharePagination, Query()],
    user: User,
    service: Service,
):
    return service.list(user["id"], collection_id, page.limit, page.offset)


@router.post("", status_code=201)
def create_share(collection_id: str, body: StorageShareCreate, user: User, service: Service):
    return service.create(user["id"], collection_id, **body.model_dump())


@router.post("/{share_id}/rotate")
def rotate_share(collection_id: str, share_id: str, user: User, service: Service):
    return service.rotate(user["id"], collection_id, share_id)


@router.delete("/{share_id}")
def revoke_share(collection_id: str, share_id: str, user: User, service: Service):
    return service.revoke(user["id"], collection_id, share_id)


async def public_read(
    request: Request,
    service: Service,
    credentials: Annotated[list[str] | None, Header(alias=STORAGE_SHARE_HEADER)] = None,
) -> PublicStorageRead:
    peer = request.client.host if request.client else None
    ip = client_ip(peer, request.headers.get("x-forwarded-for"))
    return await service.authorize(credentials[0] if credentials and len(credentials) == 1 else "", ip)


Share = Annotated[PublicStorageRead, Depends(public_read)]


@public_router.get("")
def read_view(request: Request, share: Share, service: Service):
    if request.query_params:
        raise AppError("BAD_REQUEST")
    return service.metadata(share)


@public_router.get("/files")
def list_files(share: Share, page: Annotated[StorageShareFilesQuery, Query()], service: Service):
    return service.list_files(share, page.q, page.limit, page.offset)


@public_router.get("/download")
def download_file(share: Share, service: Service):
    row, chunks = service.download(share)
    return file_download(row.name, row.content_type, row.size, chunks)


@public_router.get("/files/{file_id}/download")
def download_collection_file(file_id: str, share: Share, service: Service):
    row, chunks = service.download(share, file_id)
    return file_download(row.name, row.content_type, row.size, chunks)
