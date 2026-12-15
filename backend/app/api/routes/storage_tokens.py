"""Scoped Storage API token management and public v1 Storage collection API."""
from tempfile import SpooledTemporaryFile
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, Path as ApiPath, Query, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool

from ...core.errors import AppError
from ...schemas.envelope import EnvelopeResponse, error_responses
from ...schemas.storage_tokens import (
    StoragePublicDeletedEnvelope,
    StoragePublicFileEnvelope,
    StoragePublicFileListEnvelope,
    StorageTokenCreate,
)
from ...services.storage_tokens import StorageTokenService
from ..deps import current_user, storage_token_service
from ..file_download import file_download

STORAGE_TAG = "Storage"
router = APIRouter(prefix="/api/storage/collections/{collection_id}/tokens", tags=["storage"])
v1_router = APIRouter(prefix="/api/v1/storage/collections/{collection_id}/files", tags=[STORAGE_TAG])

storage_bearer = HTTPBearer(
    scheme_name="StorageBearer",
    bearerFormat="sttok_…",
    auto_error=False,
    description="Storage API token scoped to one Storage collection. Create it in the collection's Workflow access tab.",
)

Service = Annotated[StorageTokenService, Depends(storage_token_service)]
User = Annotated[dict, Depends(current_user)]
CollectionId = Annotated[str, ApiPath(description="ID of the Storage collection for which the token was issued.")]
FileId = Annotated[str, ApiPath(description="ID of the ready file inside the Storage collection.")]


def _bearer_secret(bearer: Annotated[HTTPAuthorizationCredentials | None, Security(storage_bearer)]) -> str | None:
    return bearer.credentials.strip() if bearer and bearer.credentials else None


TokenSecret = Annotated[str | None, Depends(_bearer_secret)]


@router.get("")
def list_tokens(collection_id: str, user: User, service: Service):
    return service.list(user["id"], collection_id)


@router.post("", status_code=201)
def create_token(collection_id: str, body: StorageTokenCreate, user: User, service: Service):
    return service.issue(user["id"], collection_id, **body.model_dump())


@router.post("/{token_id}/rotate")
def rotate_token(collection_id: str, token_id: str, user: User, service: Service):
    return service.rotate(user["id"], collection_id, token_id)


@router.delete("/{token_id}")
def revoke_token(collection_id: str, token_id: str, user: User, service: Service):
    return service.revoke(user["id"], collection_id, token_id)


@v1_router.get(
    "",
    operation_id="listStorageFiles",
    summary="List files",
    response_model=None,
    responses={
        200: {"model": StoragePublicFileListEnvelope, "description": "Paginated page of ready files inside the Storage collection."},
        **error_responses("AUTH_REQUIRED", "AUTH_TOKEN_INVALID", "STORAGE_TOKEN_SCOPE", "STORAGE_DISABLED", "VALIDATION_ERROR"),
    },
)
def public_list_files(
    collection_id: CollectionId,
    secret: TokenSecret,
    service: Service,
    q: str = Query("", max_length=255),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List or search ready files inside the token's Storage collection."""
    return service.list_files(secret, collection_id, q, limit, offset)


@v1_router.post(
    "",
    operation_id="uploadStorageFile",
    summary="Upload a file",
    status_code=201,
    response_model=None,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"},
                },
            },
        },
    },
    responses={
        201: {"model": StoragePublicFileEnvelope, "description": "Metadata of the uploaded file."},
        **error_responses(
            "STORAGE_NAME_INVALID",
            "STORAGE_UPLOAD_KEY_INVALID",
            "AUTH_REQUIRED",
            "AUTH_TOKEN_INVALID",
            "STORAGE_TOKEN_SCOPE",
            "STORAGE_DISABLED",
            "STORAGE_UPLOAD_KEY_CONFLICT",
            "STORAGE_UPLOAD_PENDING",
            "STORAGE_QUOTA_EXCEEDED",
            "PAYLOAD_TOO_LARGE",
            "VALIDATION_ERROR",
        ),
    },
)
async def public_upload_file(
    collection_id: CollectionId,
    request: Request,
    secret: TokenSecret,
    service: Service,
    x_file_name: str = Header(max_length=4096, description="Percent-encoded UTF-8 filename basename."),
    idempotency_key: str | None = Header(default=None, max_length=128, description="Optional idempotency key for safe retries."),
):
    """Upload a raw binary or text file into the token's Storage collection."""
    principal = await run_in_threadpool(service.prepare_upload, secret, collection_id)
    try:
        name = unquote(x_file_name, errors="strict")
    except UnicodeDecodeError:
        raise AppError("STORAGE_NAME_INVALID") from None
    with SpooledTemporaryFile(max_size=1024 * 1024) as payload:
        async for chunk in request.stream():
            await run_in_threadpool(payload.write, chunk)
        await run_in_threadpool(payload.seek, 0)
        created = await run_in_threadpool(
            service.upload_file,
            principal,
            name,
            request.headers.get("content-type", ""),
            payload,
            idempotency_key,
        )
        return EnvelopeResponse(created, status_code=201)


@v1_router.get(
    "/{file_id}",
    operation_id="getStorageFile",
    summary="Get file metadata",
    response_model=None,
    responses={
        200: {"model": StoragePublicFileEnvelope, "description": "Metadata for the requested Storage file."},
        **error_responses("AUTH_REQUIRED", "AUTH_TOKEN_INVALID", "STORAGE_TOKEN_SCOPE", "STORAGE_FILE_NOT_FOUND", "STORAGE_DISABLED", "VALIDATION_ERROR"),
    },
)
def public_get_file(collection_id: CollectionId, file_id: FileId, secret: TokenSecret, service: Service):
    """Return metadata for a single ready file inside the token's Storage collection."""
    return service.get_file(secret, collection_id, file_id)


@v1_router.get(
    "/{file_id}/download",
    operation_id="downloadStorageFile",
    summary="Download a file",
    response_model=None,
    responses={
        200: {
            "description": "Raw file bytes.",
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("AUTH_REQUIRED", "AUTH_TOKEN_INVALID", "STORAGE_TOKEN_SCOPE", "STORAGE_FILE_NOT_FOUND", "STORAGE_DISABLED", "VALIDATION_ERROR"),
    },
)
def public_download_file(collection_id: CollectionId, file_id: FileId, secret: TokenSecret, service: Service):
    """Stream raw bytes of a ready file with safe attachment headers."""
    row, chunks = service.download_file(secret, collection_id, file_id)
    return file_download(row.name, row.content_type, row.size, chunks)


@v1_router.delete(
    "/{file_id}",
    operation_id="deleteStorageFile",
    summary="Delete a file",
    response_model=None,
    responses={
        200: {"model": StoragePublicDeletedEnvelope, "description": "Confirmation that the file was deleted."},
        **error_responses("AUTH_REQUIRED", "AUTH_TOKEN_INVALID", "STORAGE_TOKEN_SCOPE", "STORAGE_FILE_NOT_FOUND", "STORAGE_DISABLED", "VALIDATION_ERROR"),
    },
)
def public_delete_file(collection_id: CollectionId, file_id: FileId, secret: TokenSecret, service: Service):
    """Delete a ready file when the Storage API token enables `allow_delete`."""
    return service.delete_file(secret, collection_id, file_id)
