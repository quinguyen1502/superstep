"""Response policy for public Dataset and Storage share readers and API routes."""

import re

from starlette.datastructures import MutableHeaders

DATASET_VIEW_PAGE = "/dataset-view"
PUBLIC_DATASET_VIEW = "/api/public/v1/dataset-view"
DATASET_SHARE_HEADER = "X-Dataset-Share"
SHARE_MANAGEMENT = re.compile(r"^/api/datasets/[^/]+/shares(?:/.*)?$")

STORAGE_VIEW_PAGE = "/storage-view"
PUBLIC_STORAGE_VIEW = "/api/public/v1/storage-view"
STORAGE_SHARE_HEADER = "X-Storage-Share"
STORAGE_SHARE_MANAGEMENT = re.compile(r"^/api/storage/collections/[^/]+/shares(?:/.*)?$")
STORAGE_TOKEN_MANAGEMENT = re.compile(r"^/api/storage/collections/[^/]+/tokens(?:/.*)?$")

PUBLIC_VIEW_HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex",
    "Referrer-Policy": "no-referrer",
}


def share_response_headers(path: str) -> dict[str, str]:
    normalized = path.lower().rstrip("/")
    if (
        normalized in (DATASET_VIEW_PAGE, STORAGE_VIEW_PAGE)
        or path == PUBLIC_DATASET_VIEW
        or path.startswith(PUBLIC_DATASET_VIEW + "/")
        or path == PUBLIC_STORAGE_VIEW
        or path.startswith(PUBLIC_STORAGE_VIEW + "/")
    ):
        return PUBLIC_VIEW_HEADERS
    if (
        SHARE_MANAGEMENT.fullmatch(path)
        or STORAGE_SHARE_MANAGEMENT.fullmatch(path)
        or STORAGE_TOKEN_MANAGEMENT.fullmatch(path)
    ):
        return {"Cache-Control": "no-store"}
    return {}


class DatasetShareHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        policy = share_response_headers(scope.get("path", "")) if scope["type"] == "http" else {}
        if not policy:
            return await self.app(scope, receive, send)

        async def apply_headers(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(policy)
            await send(message)

        return await self.app(scope, receive, apply_headers)
