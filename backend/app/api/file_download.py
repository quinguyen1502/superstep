"""Attachment responses for private user files."""
from urllib.parse import quote
from fastapi.responses import StreamingResponse


def file_download(name: str, mime: str, size: int, chunks) -> StreamingResponse:
    ascii_name = "".join(c for c in name if 32 <= ord(c) < 127 and c not in '"\\') or "file"
    return StreamingResponse(chunks, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}",
        "Content-Length": str(size),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Security-Policy": "sandbox",
    })
