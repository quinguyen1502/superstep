"""Admin-controlled builds and trusted runtime resolution of Code environment versions."""
from __future__ import annotations
import re
import time
from threading import Thread
from uuid import uuid4
from ..core import config, permissions as P
from ..core.errors import AppError
from ..engine import code_languages
from ..engine.code_runtime import CodeEnvironmentBinding
from ..engine.sandbox import code_images
from ..models import CodeEnvironment
from ..repositories.code_environments import CodeEnvironmentRepository

_VERSION_ID = re.compile(r"[0-9a-f]{32}")


def summary(row: CodeEnvironment, *, admin: bool) -> dict:
    result = {
        "id": row.id, "name": row.name, "language": row.language,
        "version": row.version, "packages": row.packages, "status": row.status,
    }
    if admin:
        result["error"] = row.error
    return result


class CodeEnvironmentService:
    def __init__(self, repo: CodeEnvironmentRepository, access, audit):
        self.repo, self.access, self.audit = repo, access, audit

    def resolve(self, version_id: object, language: str) -> CodeEnvironmentBinding:
        if not config.code_environments_enabled():
            raise AppError("CODE_ENVIRONMENT_DISABLED")
        if isinstance(version_id, str) and _VERSION_ID.fullmatch(version_id):
            row = self.repo.get(version_id)
            if (row and row.status == "ready" and row.language == language
                    and code_images.IMAGE_ID.fullmatch(row.image or "")):
                return CodeEnvironmentBinding(row.image, tuple(row.packages))
        raise AppError("CODE_ENVIRONMENT_UNAVAILABLE")

    def _expire_build(self) -> None:
        self.repo.expire_build(time.time() - code_images.BUILD_SECONDS - 90)

    def list(self, uid: str, *, admin: bool = False) -> dict:
        if admin:
            self.access.require(uid, P.USERS_MANAGE)
        enabled = config.code_environments_enabled()
        if admin and enabled:
            self._expire_build()
        items = self.repo.list(ready_only=not admin) if enabled else []
        return {
            "enabled": enabled, "languages": code_languages.enabled() if enabled else [],
            "items": [summary(row, admin=admin) for row in items],
        }

    def start(self, uid: str, name: str, language: str, packages: list[str]) -> dict:
        self.access.require(uid, P.USERS_MANAGE)
        if not config.code_environments_enabled():
            raise AppError("CODE_ENVIRONMENT_DISABLED")
        code_languages.get(language)
        name = " ".join(name.split())
        if not name:
            raise AppError("CODE_ENVIRONMENT_NAME_REQUIRED")
        try:
            specs = code_images.validate_packages(language, packages)
        except ValueError as exc:
            raise AppError("CODE_ENVIRONMENT_PACKAGE_INVALID", spec=str(exc)) from None
        self._expire_build()
        row = self.repo.start(uuid4().hex, name, language, specs, time.time())
        if row is None:
            raise AppError("CODE_ENVIRONMENT_BUILD_BUSY")
        self.audit.record(uid, "system.code_environment_build", "code_environment", row.id, row.name,
                          language=row.language, version=row.version, packages=row.packages)
        Thread(target=self._build, args=(row,), daemon=True, name="code-environment-build").start()
        return summary(row, admin=True)

    def _build(self, row: CodeEnvironment) -> None:
        try:
            image = code_images.build_environment(row.id, row.language, row.packages)
        except code_images.BuildError as exc:
            self.repo.finish(row.id, image=None, error=str(exc))
        else:
            self.repo.finish(row.id, image=image, error=None)
