"""Systemd timer and cron schedule generation for recurring CLI backups."""
from __future__ import annotations

import os
import shlex
from pathlib import Path

from superstep.cli.backup_archive import _ATTACHMENTS
from superstep.cli.docker import Docker
from superstep.cli.install import _write_private

_CRON = {"daily": "0 3 * * *", "weekly": "0 3 * * 0"}


def schedule_units(directory: Path, record: dict, period: str) -> tuple[str, str, str]:
    """Systemd unit text. ExecStart is the backup script inside `directory`."""
    unit = f"superstep-backup-{record['name']}"
    service = (
        "[Unit]\n"
        f"Description=Superstep backup ({record['name']})\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart={directory / 'backup.sh'}\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )
    timer = (
        "[Unit]\n"
        f"Description=Superstep backup schedule ({record['name']})\n\n"
        "[Timer]\n"
        f"OnCalendar={period}\n"
        "Persistent=true\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    return unit, service, timer


def install_schedule(directory: Path, record: dict, docker: Docker, dest: Path, period: str, keep: int) -> str:
    """Write the docker-only script and a user timer, or cron when systemd is missing."""
    dest.mkdir(parents=True, exist_ok=True)
    script = directory / "backup.sh"
    _write_private(script, _shell(directory, dest, record, keep))
    os.chmod(script, 0o700)
    unit, service, timer = schedule_units(directory, record, period)
    _write_private(directory / f"{unit}.service", service)
    _write_private(directory / f"{unit}.timer", timer)
    if docker.systemd_user():
        user = Path.home() / ".config" / "systemd" / "user"
        user.mkdir(parents=True, exist_ok=True)
        _write_private(user / f"{unit}.service", service)
        _write_private(user / f"{unit}.timer", timer)
        docker.enable_timer(f"{unit}.timer")
        return "systemd"
    line = f"{_CRON[period]} {shlex.quote(str(script))}"
    _write_private(directory / "backup.cron", f"# {unit} start\n{line}\n# {unit} end\n")
    docker.install_cron(unit, line)
    return "cron"


def _shell(directory: Path, dest: Path, record: dict, keep: int) -> str:
    name = str(record["name"])
    topology = record.get("topology") or "single"
    service = "api" if topology == "full" else "superstep"
    volumes = " ".join(shlex.quote(str(item)) for item in (record.get("volumes") or {}).values())
    volume_check = ""
    if volumes:
        volume_check = (
            f"for vol in {volumes}; do\n"
            "  grep -F -q \"$vol\" \"$dir/instance.json\"\n"
            "done\n"
        )
    volume_size = ""
    if volumes:
        volume_size = f"""for vol in {volumes}; do
  token=$(docker system df -v 2>/dev/null | awk -v vol="$vol" '$1 == vol {{ print $NF; exit }}' || true)
  vol_bytes=$(printf '%s' "$token" | awk '{{ n=$0; u=$0; gsub(/[^0-9.]/, "", n); gsub(/[0-9.]/, "", u); u=toupper(u); m=1; if (u=="KB"||u=="K") m=1000; else if (u=="MB"||u=="M") m=1000000; else if (u=="GB"||u=="G") m=1000000000; else if (u=="KIB") m=1024; else if (u=="MIB") m=1048576; else if (u=="GIB") m=1073741824; if (n=="") n=0; printf "%.0f", n*m }}')
  need=$((need + vol_bytes))
done
"""
    quoted_dir = shlex.quote(str(directory))
    quoted_dest = shlex.quote(str(dest))
    database = "database.dump" if topology == "full" else "database.sqlite"
    dump = (
        'docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" exec -T postgres pg_dump -U studio -d studio -Fc > "$work/database.dump"'
        if topology == "full"
        else 'docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" exec -T superstep python -c \'import sqlite3\nsrc = sqlite3.connect("/data/studio.db")\ndst = sqlite3.connect("/tmp/superstep-online.db")\nsrc.backup(dst)\ndst.close()\nsrc.close()\n\'\n'
        '  docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" cp superstep:/tmp/superstep-online.db "$work/database.sqlite"'
    )
    fallback = (
        'docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" up -d postgres\n'
        '  docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" exec -T postgres pg_dump -U studio -d studio -Fc > "$work/database.dump"'
        if topology == "full"
        else 'docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" cp superstep:/data/studio.db "$work/database.sqlite"'
    )
    return f"""#!/bin/sh
# Calls docker only. Prune runs after a successful backup.
set -eu
dir={quoted_dir}
dest={quoted_dest}
name={shlex.quote(name)}
keep={int(keep)}
topology={shlex.quote(topology)}
service={shlex.quote(service)}
database={shlex.quote(database)}
prune() {{
  found=$(ls -1t "$dest"/superstep-backup-"$name"-*.tar.gz 2>/dev/null || true)
  if [ -z "$found" ]; then
    return 0
  fi
  printf '%s\\n' "$found" | awk -v keep="$keep" 'NR > keep {{ print }}' | while IFS= read -r old; do
    rm -f "$old"
  done
}}
if [ "${{1:-}}" = "prune" ]; then
  prune
  exit 0
fi
{volume_check}free_kb=$(df -Pk "$dest" | awk 'NR==2 {{ print $4 }}')
need=$(wc -c < "$dir/.env")
need=$((need + $(wc -c < "$dir/compose.yml")))
{volume_size}if [ "${{free_kb:-0}}" -lt $(( (need + 1023) / 1024 )) ]; then
  echo "not enough disk" >&2
  exit 1
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
umask 077
if ! {{
{dump}
}}; then
  docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" stop
  if ! {{
{fallback}
  }}; then
    docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" up -d
    exit 1
  fi
  docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" up -d
fi
cp "$dir/.env" "$work/.env"
cp "$dir/compose.yml" "$work/compose.yml"
awk -F= '$1 == "STUDIO_SECRET_KEY" {{ print substr($0, index($0, "=") + 1); exit }}' "$dir/.env" > "$work/secret.key"
if [ ! -s "$work/secret.key" ]; then
  docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" cp "$service:/data/secret.key" "$work/secret.key"
fi
version=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\\([^"]*\\)".*/\\1/p' "$dir/instance.json" | head -n 1)
created=$(date -u +%Y-%m-%dT%H:%M:%SZ)
stamp=$(date -u +%Y%m%dT%H%M%SZ)
storage=$(awk -F= '$1 == "STUDIO_ATTACHMENT_STORAGE" {{ print substr($0, index($0, "=") + 1); exit }}' "$dir/.env")
storage=${{storage:-db}}
included=false
files=""
if [ "$storage" = "fs" ]; then
  docker compose -p "$name" --project-directory "$dir" -f "$dir/compose.yml" exec -T "$service" python -m app.admin_cmd attachments-export > "$work/{_ATTACHMENTS}"
  included=true
  files={_ATTACHMENTS}
fi
# s3: the manifest names the bucket and prefix whose objects are not in the archive, like a manual backup
json_text() {{ printf '%s' "$1" | sed -e 's/\\\\/\\\\\\\\/g' -e 's/"/\\\\"/g'; }}
s3=""
if [ "$storage" = "s3" ]; then
  bucket=$(awk -F= '$1 == "STUDIO_ATTACHMENT_S3_BUCKET" {{ print substr($0, index($0, "=") + 1); exit }}' "$dir/.env")
  prefix=$(awk -F= '$1 == "STUDIO_ATTACHMENT_S3_PREFIX" {{ print substr($0, index($0, "=") + 1); exit }}' "$dir/.env")
  s3=', "attachment_s3": {{"bucket": "'"$(json_text "$bucket")"'", "prefix": "'"$(json_text "$prefix")"'"}}'
fi
printf '%s\\n' "{{" '"format": 1,' '"server_version": "'"$version"'",' '"topology": "'"$topology"'",' '"name": "'"$name"'",' '"created": "'"$created"'",' '"database": "'"$database"'",' '"attachment_storage": "'"$storage"'",' '"attachments_included": '"$included$s3" "}}" > "$work/manifest.json"
mkdir -p "$dest"
archive="$dest/superstep-backup-$name-$stamp.tar.gz"
tar -czf "$archive" -C "$work" manifest.json "$database" secret.key .env compose.yml $files
chmod 0600 "$archive"
prune
"""
