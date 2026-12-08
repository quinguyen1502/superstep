"""`backup` and `restore`. `create_backup` and `restore_archive` are what upgrade calls."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from superstep.cli.backup_archive import (
    _ATTACHMENTS, _FORMAT, _MEMBERS, _SPILLED, BackupError,
    _accept, _drop_spill, _env_with_secret, _manifest, _newer, _parts,
    _peek_manifest, _read_archive, _spill_file, _write_archive, _write_private_bytes,
)
from superstep.cli.backup_schedule import _CRON, _shell, install_schedule, schedule_units
from superstep.cli.docker import Docker, DockerError
from superstep.cli.i18n import Catalog
from superstep.cli.install import InstallError, _load, _write_private
from superstep.cli.status import _read_env

__all__ = [
    "BackupError", "_ATTACHMENTS", "_CRON", "_FORMAT", "_MEMBERS", "_SPILLED",
    "_accept", "_drop_spill", "_env_with_secret", "_manifest", "_newer", "_parts",
    "_peek_manifest", "_read_archive", "_shell", "_spill_file", "_write_archive",
    "_write_private_bytes", "add_commands", "cmd_backup", "cmd_restore",
    "create_backup", "install_schedule", "restore_archive", "schedule_units",
]

_EXPORT = ["python", "-m", "app.admin_cmd", "attachments-export"]
_IMPORT = ["python", "-m", "app.admin_cmd", "attachments-import"]
_SQLITE_PY = (
    "import sqlite3\n"
    "src = sqlite3.connect('/data/studio.db')\n"
    "dst = sqlite3.connect('/tmp/superstep-online.db')\n"
    "src.backup(dst)\n"
    "dst.close()\n"
    "src.close()\n"
)
_PG_DUMP = ["pg_dump", "-U", "studio", "-d", "studio", "-Fc"]
_PG_RESTORE = ["pg_restore", "-U", "studio", "-d", "studio", "--clean", "--if-exists", "/tmp/superstep-restore.dump"]


def add_commands(commands, common, catalog: Catalog) -> None:
    backup = _parser(commands, common, catalog, "backup", "help.backup", "example.backup")
    backup.add_argument("--to", help=catalog.format("help.to"))
    backup.add_argument("--schedule", choices=("daily", "weekly"), help=catalog.format("help.schedule"))
    backup.add_argument("--keep", type=int, help=catalog.format("help.keep"))
    backup.add_argument("--include-attachments", action="store_true", help=catalog.format("help.include_attachments"))
    backup.add_argument("--name", help=catalog.format("help.name"))
    backup.add_argument("--dir", help=catalog.format("help.dir"))
    backup.set_defaults(run=cmd_backup)

    restore = _parser(commands, common, catalog, "restore", "help.restore", "example.restore")
    restore.add_argument("archive", help=catalog.format("help.restore"))
    restore.add_argument("--yes", action="store_true", help=catalog.format("help.confirm_yes"))
    restore.add_argument("--force", action="store_true", help=catalog.format("help.restore_force"))
    restore.add_argument("--name", help=catalog.format("help.name"))
    restore.add_argument("--dir", help=catalog.format("help.dir"))
    restore.set_defaults(run=cmd_restore)


def cmd_backup(args, catalog, json_mode, _client, _parser, docker: Docker) -> int:
    try:
        directory, record = _load(args)
        dest = Path(args.to) if args.to else directory
        if args.schedule or args.keep is not None:
            if args.schedule not in _CRON or not isinstance(args.keep, int) or args.keep < 1:
                raise BackupError("SCHEDULE", "error.schedule")
            kind = install_schedule(directory, record, docker, dest, args.schedule, args.keep)
            payload = {"ok": True, "schedule": args.schedule, "keep": args.keep, "timer": kind, "name": record["name"]}
            if not json_mode:
                _write_err(catalog.format(f"schedule.{kind}", period=args.schedule, keep=str(args.keep)) + "\n")
                return 0
        else:
            archive = create_backup(directory, record, docker, dest, include_attachments=args.include_attachments)
            payload = {"ok": True, "archive": str(archive), "name": record["name"]}
            note = _bucket_note(_peek_manifest(archive))
            if note:
                payload["warning"] = catalog.format(note[0], **note[1])
            if not json_mode:
                _write_err(catalog.format("backup.wrote", archive=str(archive)) + "\n")
                if note:
                    _write_err(catalog.format(note[0], **note[1]) + "\n")
                return 0
    except BackupError as exc:
        return _fail(json_mode, catalog, exc.code, exc.key, **exc.fmt)
    except InstallError as exc:
        return _fail(json_mode, catalog, exc.code, exc.key, **exc.fmt)
    except DockerError as exc:
        return _fail(json_mode, catalog, "DOCKER", "error.docker_failed", message=exc.message)
    _write_json(payload)
    return 0


def cmd_restore(args, catalog, json_mode, _client, _parser, docker: Docker) -> int:
    try:
        directory, record = _load(args)
        archive = Path(args.archive)
        manifest = _peek_manifest(archive)
        _accept(manifest)
        _check_storage(manifest, directory, args.force)
        _confirm(args, catalog, record)
        restore_archive(directory, record, docker, archive, keep_storage=args.force)
        note = _bucket_note(manifest)
    except BackupError as exc:
        return _fail(json_mode, catalog, exc.code, exc.key, **exc.fmt)
    except InstallError as exc:
        return _fail(json_mode, catalog, exc.code, exc.key, **exc.fmt)
    except DockerError as exc:
        return _fail(json_mode, catalog, "DOCKER", "error.docker_failed", message=exc.message)
    if json_mode:
        payload = {"ok": True, "name": record["name"]}
        if note:
            payload["warning"] = catalog.format(note[0], **note[1])
        _write_json(payload)
    else:
        _write_err(catalog.format("restore.done", name=record["name"]) + "\n")
        if note:
            _write_err(catalog.format(note[0], **note[1]) + "\n")
    return 0


def create_backup(directory: Path, record: dict, docker: Docker, dest: Path, include_attachments: bool = False) -> Path:
    """Write one archive and return its path. A short disk raises before any stop or file."""
    parent = dest if dest.is_dir() else dest.parent
    if not parent.is_dir() or (dest.exists() and not dest.is_dir()):
        raise BackupError("ARCHIVE", "error.archive")
    if docker.disk_free_bytes(str(parent)) < _estimate(docker, directory, record):
        raise BackupError("DISK", "error.disk")
    member, blob = _dump(docker, str(directory), record, parent)
    files = None
    try:
        env = _read_env(directory / ".env")
        storage = _storage(env)
        if storage == "fs" or (storage == "s3" and include_attachments):
            files = _export_attachments(docker, str(directory), record, parent, storage == "s3")
        env_text = (directory / ".env").read_text(encoding="utf-8") if (directory / ".env").is_file() else ""
        compose = (directory / "compose.yml").read_text(encoding="utf-8") if (directory / "compose.yml").is_file() else ""
        secret = _secret_bytes(docker, directory, record, _read_env(directory / ".env"))
        created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest = {
            "format": _FORMAT,
            "server_version": str(record.get("version") or ""),
            "topology": record.get("topology") or "single",
            "name": record["name"],
            "created": created,
            "database": member,
            "attachment_storage": storage,
            "attachments_included": files is not None,
        }
        if storage == "s3":
            manifest["attachment_s3"] = {"bucket": env.get("STUDIO_ATTACHMENT_S3_BUCKET") or "", "prefix": env.get("STUDIO_ATTACHMENT_S3_PREFIX") or ""}
        dest.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive = dest / f"superstep-backup-{record['name']}-{stamp}.tar.gz"
        members = {
            "manifest.json": json.dumps(manifest).encode("utf-8"),
            member: blob,
            "secret.key": secret,
            ".env": _env_with_secret(env_text, secret).encode("utf-8"),
            "compose.yml": compose.encode("utf-8"),
        }
        if files is not None:
            members[_ATTACHMENTS] = files
        _write_archive(archive, members)
        record["secret_backed_up"] = True
        _write_private(directory / "instance.json", json.dumps(record, indent=2) + "\n")
        return archive
    finally:
        for spilled in (blob, files):
            if isinstance(spilled, Path):
                spilled.unlink(missing_ok=True)


def restore_archive(directory: Path, record: dict, docker: Docker, archive: Path, keep_storage: bool = False) -> None:
    """Replace instance data from an archive. The caller has already confirmed the name."""
    members = _read_archive(archive, directory)
    try:
        _restore_members(directory, record, docker, members, keep_storage)
    finally:
        _drop_spill(members)


def _storage(env: dict) -> str:
    return (env.get("STUDIO_ATTACHMENT_STORAGE") or "db").strip() or "db"


def _check_storage(manifest: dict, directory: Path, force: bool) -> None:
    archived = manifest.get("attachment_storage") or "db"
    target = _storage(_read_env(directory / ".env"))
    if archived != target and not force:
        raise BackupError("STORAGE_MISMATCH", "error.storage_mismatch", archived=archived, target=target)


def _bucket_note(manifest: dict):
    if manifest.get("attachment_storage") != "s3" or manifest.get("attachments_included"):
        return None
    s3 = manifest.get("attachment_s3") or {}
    return ("backup.bucket_not_included", {"bucket": s3.get("bucket") or "?", "prefix": s3.get("prefix") or "/"})


def _export_attachments(docker: Docker, directory: str, record: dict, spill: Path, include_s3: bool):
    service = "api" if record.get("topology") == "full" else "superstep"
    command = _EXPORT + (["--include-s3"] if include_s3 else [])
    sink = getattr(docker, "exec_to_file", None)
    if sink is None:
        return docker.exec_bytes(directory, record["name"], service, command)
    target = _spill_file(spill, ".tar")
    try:
        sink(directory, record["name"], service, command, target)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target


def _import_attachments(docker: Docker, directory: str, project: str, service: str, files) -> None:
    feed = getattr(docker, "exec_from_file", None)
    if isinstance(files, Path) and feed is not None:
        feed(directory, project, service, list(_IMPORT), files)
    else:
        docker.exec_bytes(directory, project, service, list(_IMPORT), stdin=files.read_bytes() if isinstance(files, Path) else files)


def _keep_attachment_settings(archived_env: str, current: Path) -> str:
    mine = [line for line in (current.read_text(encoding="utf-8").splitlines() if current.is_file() else []) if line.startswith("STUDIO_ATTACHMENT_")]
    kept = [line for line in archived_env.splitlines() if not line.startswith("STUDIO_ATTACHMENT_")]
    return "\n".join(kept + mine) + "\n"


def _restore_members(directory: Path, record: dict, docker: Docker, members: dict, keep_storage: bool = False) -> None:
    manifest = _manifest(members)
    _accept(manifest)
    for name in ("manifest.json", ".env", "compose.yml", "secret.key"):
        if name not in members:
            raise BackupError("ARCHIVE", "error.archive")
    db_name = manifest.get("database")
    if db_name not in members:
        raise BackupError("ARCHIVE", "error.archive")
    secret = members["secret.key"]
    folder = str(directory)
    project = record["name"]
    topology = manifest.get("topology") or record.get("topology") or "single"
    docker.compose(folder, project, ["stop"])
    try:
        env_text = members[".env"].decode("utf-8")
        if keep_storage:
            env_text = _keep_attachment_settings(env_text, directory / ".env")
        _write_private(directory / ".env", _env_with_secret(env_text, secret))
        _write_private(directory / "compose.yml", members["compose.yml"].decode("utf-8"))
        _write_private_bytes(directory / "secret.key", secret)
        if topology == "full":
            docker.compose(folder, project, ["up", "-d", "postgres"])
            docker.copy_to(folder, project, "postgres", "/tmp/superstep-restore.dump", members[db_name])
            docker.exec_bytes(folder, project, "postgres", _PG_RESTORE)
            docker.copy_to(folder, project, "api", "/data/secret.key", secret)
            _own(docker, folder, project, "api", "/data/secret.key")
        else:
            _remove_sqlite_sidecars(docker, folder, project)
            docker.copy_to(folder, project, "superstep", "/data/studio.db", members[db_name])
            docker.copy_to(folder, project, "superstep", "/data/secret.key", secret)
            _own(docker, folder, project, "superstep", "/data/studio.db", "/data/secret.key")
    finally:
        docker.compose(folder, project, ["up", "-d"])
    url = record.get("public_url") or ""
    if url and not docker.wait_healthy(url):
        raise BackupError("UNHEALTHY", "error.health", url=url)
    if _ATTACHMENTS in members:
        _import_attachments(docker, folder, project, "api" if topology == "full" else "superstep", members[_ATTACHMENTS])
    record["secret_backed_up"] = True
    _write_private(directory / "instance.json", json.dumps(record, indent=2) + "\n")


def _dump(docker: Docker, directory: str, record: dict, spill: Path):
    project = record["name"]
    if (record.get("topology") or "single") == "full":
        try:
            return _pg_dump(docker, directory, project, spill)
        except DockerError:
            try:
                docker.compose(directory, project, ["stop"])
                docker.compose(directory, project, ["up", "-d", "postgres"])
                return _pg_dump(docker, directory, project, spill)
            finally:
                docker.compose(directory, project, ["up", "-d"])
    try:
        docker.exec_bytes(directory, project, "superstep", ["python", "-c", _SQLITE_PY])
        return "database.sqlite", docker.copy_from(directory, project, "superstep", "/tmp/superstep-online.db")
    except DockerError:
        try:
            docker.compose(directory, project, ["stop"])
            return "database.sqlite", docker.copy_from(directory, project, "superstep", "/data/studio.db")
        finally:
            docker.compose(directory, project, ["up", "-d"])


def _pg_dump(docker: Docker, directory: str, project: str, spill: Path):
    sink = getattr(docker, "exec_to_file", None)
    if sink is None:
        return "database.dump", docker.exec_bytes(directory, project, "postgres", _PG_DUMP)
    target = _spill_file(spill, ".dump")
    try:
        sink(directory, project, "postgres", list(_PG_DUMP), target)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return "database.dump", target


def _remove_sqlite_sidecars(docker: Docker, directory: str, project: str) -> None:
    script = (
        "import os\n"
        "for name in ('studio.db-wal', 'studio.db-shm'):\n"
        "    try:\n"
        "        os.remove('/data/' + name)\n"
        "    except FileNotFoundError:\n"
        "        pass\n"
    )
    docker.compose(directory, project, [
        "run", "--rm", "--no-deps", "--user", "root", "--entrypoint", "python",
        "superstep", "-c", script,
    ])


def _own(docker: Docker, directory: str, project: str, service: str, *paths: str) -> None:
    docker.compose(directory, project, [
        "run", "--rm", "--no-deps", "--user", "root", "--entrypoint", "chown",
        service, "studio:studio", *paths,
    ])


def _secret_bytes(docker: Docker, directory: Path, record: dict, env: dict) -> bytes:
    value = env.get("STUDIO_SECRET_KEY") or ""
    if value:
        return value.encode("utf-8")
    service = "api" if record.get("topology") == "full" else "superstep"
    return docker.copy_from(str(directory), record["name"], service, "/data/secret.key")


def _estimate(docker: Docker, directory: Path, record: dict) -> int:
    total = 0
    for name in (record.get("volumes") or {}).values():
        total += docker.volume_bytes(str(name))
    for filename in (".env", "compose.yml"):
        path = directory / filename
        if path.is_file():
            total += path.stat().st_size
    return max(total, 1)


def _confirm(args, catalog: Catalog, record: dict) -> None:
    expected = str(record.get("name") or "")
    if args.yes:
        if args.name != expected:
            raise BackupError("CONFIRM", "error.confirm_name")
        return
    _write_err(catalog.format("prompt.restore", name=expected) + " ")
    if input("").strip() != expected:
        raise BackupError("CONFIRM", "error.confirm_name")


def _parser(commands, common, catalog: Catalog, name: str, help_key: str, example_key: str):
    import argparse
    return commands.add_parser(
        name,
        parents=[common],
        help=catalog.format(help_key),
        description=catalog.format(help_key),
        epilog=catalog.format(example_key),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )


def _fail(json_mode: bool, catalog: Catalog, code: str, key: str, **fmt: str) -> int:
    from superstep.cli.install import _fail as fail
    return fail(json_mode, catalog, code, key, **fmt)


def _write_err(text: str) -> None:
    from superstep.cli import _write_err as write_err
    write_err(text)


def _write_json(payload: dict) -> None:
    from superstep.cli import _write_json as write_json
    write_json(payload)
