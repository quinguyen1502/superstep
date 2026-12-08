"""Build a dependency-only Docker image from a fixed recipe and exact package specs."""
from __future__ import annotations
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from .container import docker_exe

BUILD_SECONDS = 300
DENO_LOCK = "/opt/superstep/deno.lock"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
_PYTHON_SPEC = re.compile(
    r"([a-zA-Z0-9][a-zA-Z0-9._-]*)==(\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?)"
)
_DENO_SPEC = re.compile(
    r"((?:npm:(?:@[a-z0-9][a-z0-9._-]*/)?|jsr:@[a-z0-9][a-z0-9._-]*/)"
    r"[a-z0-9][a-z0-9._-]*)@(\d+\.\d+\.\d+(?:-[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*)?)"
)

_DOCKERFILES = {
    "python": """FROM python:3.12-slim
RUN python -m venv /opt/superstep/venv
COPY requirements.txt /opt/superstep/
RUN /opt/superstep/venv/bin/python -m pip --isolated install --disable-pip-version-check \\
    --no-cache-dir --progress-bar off --only-binary=:all: --index-url https://pypi.org/simple \\
    --report /opt/superstep/pip-report.json -r /opt/superstep/requirements.txt
ENV PATH="/opt/superstep/venv/bin:${PATH}"
ENTRYPOINT []
""",
    "typescript": f"""FROM denoland/deno:debian-2.9.8
ENV DENO_DIR=/opt/superstep/deno-cache NO_COLOR=1 DENO_NO_UPDATE_CHECK=1
COPY deps.ts /opt/superstep/
RUN deno cache --no-config --node-modules-dir=none --allow-import=jsr.io:443,registry.npmjs.org:443 --lock={DENO_LOCK} /opt/superstep/deps.ts \\
    && chmod -R a+rX /opt/superstep
ENTRYPOINT []
""",
}


def validate_packages(language: str, packages: list[str]) -> list[str]:
    """Return trimmed specs or fail before input reaches a build context."""
    pattern = _PYTHON_SPEC if language == "python" else _DENO_SPEC
    seen = set()
    result = []
    for raw in packages:
        spec = raw.strip()
        match = pattern.fullmatch(spec)
        if not match:
            raise ValueError(spec)
        name = match[1]
        if language == "python":
            name = re.sub(r"[-_.]+", "-", name.lower())
        if name in seen:
            raise ValueError(spec)
        seen.add(name)
        result.append(spec)
    return result


class BuildError(Exception):
    pass


def build_environment(version_id: str, language: str, packages: list[str]) -> str:
    """Use a separate context containing only generated dependency files."""
    with TemporaryDirectory(prefix="superstep-code-env-") as path:
        context = Path(path)
        specs = validate_packages(language, packages)
        if language == "python":
            (context / "requirements.txt").write_text("\n".join(specs) + "\n", encoding="utf-8")
        else:
            (context / "deps.ts").write_text("".join(f"import {json.dumps(spec)};\n" for spec in specs), encoding="utf-8")
        (context / "Dockerfile").write_text(_DOCKERFILES[language], encoding="utf-8")
        tag = f"superstep-code-env:{version_id}"
        try:
            with TemporaryFile() as log:
                result = subprocess.run(
                    [docker_exe(), "build", "--no-cache", "--tag", tag, "."],
                    cwd=context, stdin=subprocess.DEVNULL, stdout=log, stderr=log, timeout=BUILD_SECONDS,
                )
                if result.returncode:
                    log.seek(max(0, log.tell() - 2400))
                    raise BuildError(log.read().decode("utf-8", errors="replace").strip())
            image = subprocess.check_output(
                [docker_exe(), "image", "inspect", "--format", "{{.Id}}", tag],
                text=True, stderr=subprocess.DEVNULL, timeout=15,
            ).strip()
        except (OSError, subprocess.SubprocessError) as exc:
            raise BuildError(type(exc).__name__) from exc
        if not IMAGE_ID.fullmatch(image):
            raise BuildError("Docker did not return an immutable image ID.")
        return image
