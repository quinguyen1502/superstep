"""Archive packaging, manifest validation, version checks, and private file helpers for backups."""
from __future__ import annotations

import io
import json
import os
import shutil
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import superstep

_FORMAT = 1
_ATTACHMENTS = "attachments.tar"
_MEMBERS = {"manifest.json", "database.sqlite", "database.dump", "secret.key", ".env", "compose.yml", _ATTACHMENTS}
_SPILLED = {"database.dump", _ATTACHMENTS}


class BackupError(Exception):
    def __init__(self, code: str, key: str, **fmt: str):
        self.code = code
        self.key = key
        self.fmt = fmt


def _spill_file(directory: Path, suffix: str) -> Path:
    """Create a temp file in `directory`, the folder whose free space was checked."""
    directory.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".superstep-", suffix=suffix, dir=directory)
    os.close(fd)
    return Path(name)


def _accept(manifest: dict) -> None:
    if manifest.get("format") != _FORMAT:
        raise BackupError("FORMAT", "error.format", format=str(manifest.get("format")))
    server = str(manifest.get("server_version") or "")
    cli = superstep.__version__
    if not server or _newer(server, cli):
        raise BackupError("VERSION", "error.newer", server=server or "unknown", cli=cli)


def _newer(server: str, cli: str) -> bool:
    left, right = _parts(server), _parts(cli)
    size = max(len(left), len(right), 1)
    left.extend([0] * (size - len(left)))
    right.extend([0] * (size - len(right)))
    return left > right


def _parts(value: str) -> list[int]:
    parts = []
    for piece in value.split("."):
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        if not digits:
            break
        parts.append(int(digits))
    return parts


def _manifest(members: dict) -> dict:
    try:
        manifest = json.loads(members["manifest.json"].decode("utf-8"))
    except (KeyError, UnicodeError, json.JSONDecodeError):
        raise BackupError("ARCHIVE", "error.archive")
    if not isinstance(manifest, dict):
        raise BackupError("ARCHIVE", "error.archive")
    return manifest


def _peek_manifest(path: Path) -> dict:
    """Read only manifest.json without decompressing database blobs prematurely."""
    if not path.is_file():
        raise BackupError("ARCHIVE", "error.archive")
    try:
        with tarfile.open(path, "r:gz") as tar:
            for info in tar.getmembers():
                if Path(info.name).name != "manifest.json" or not info.isfile():
                    continue
                handle = tar.extractfile(info)
                if handle is None:
                    break
                return _manifest({"manifest.json": handle.read()})
    except (tarfile.TarError, OSError, EOFError):
        raise BackupError("ARCHIVE", "error.archive")
    raise BackupError("ARCHIVE", "error.archive")


def _read_archive(path: Path, spill: Path) -> dict:
    if not path.is_file():
        raise BackupError("ARCHIVE", "error.archive")
    found = {}
    try:
        with tarfile.open(path, "r:gz") as tar:
            for info in tar.getmembers():
                name = Path(info.name).name
                if not info.isfile() or name not in _MEMBERS:
                    continue
                handle = tar.extractfile(info)
                if handle is None:
                    continue
                if name in _SPILLED:
                    dest = _spill_file(spill, ".dump" if name == "database.dump" else ".tar")
                    try:
                        with dest.open("wb") as out:
                            shutil.copyfileobj(handle, out)
                    except Exception:
                        dest.unlink(missing_ok=True)
                        raise
                    found[name] = dest
                else:
                    found[name] = handle.read()
    except (tarfile.TarError, OSError, EOFError):
        _drop_spill(found)
        raise BackupError("ARCHIVE", "error.archive")
    if "manifest.json" not in found:
        _drop_spill(found)
        raise BackupError("ARCHIVE", "error.archive")
    return found


def _drop_spill(members: dict) -> None:
    for value in members.values():
        if isinstance(value, Path):
            value.unlink(missing_ok=True)


def _write_archive(path: Path, members: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as raw:
        with tarfile.open(fileobj=raw, mode="w:gz") as tar:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.mode = 0o600
                info.mtime = int(datetime.now(timezone.utc).timestamp())
                if isinstance(data, Path):
                    info.size = data.stat().st_size
                    with data.open("rb") as handle:
                        tar.addfile(info, handle)
                else:
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
    os.chmod(path, 0o600)


def _write_private_bytes(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    os.chmod(path, 0o600)


def _env_with_secret(text: str, secret: bytes) -> str:
    value = secret.decode("utf-8")
    lines = []
    found = False
    for line in text.splitlines():
        if line.startswith("STUDIO_SECRET_KEY="):
            lines.append("STUDIO_SECRET_KEY=" + value)
            found = True
        else:
            lines.append(line)
    if not found:
        lines.append("STUDIO_SECRET_KEY=" + value)
    return "\n".join(lines) + "\n"
