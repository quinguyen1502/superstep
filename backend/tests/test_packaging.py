"""Packaging, multi-stage Dockerfile, and CI workflow invariants."""
import pathlib
import re
import tomllib
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _pkg_name(spec: str) -> str:
    return re.split(r"[<>=\[!;\s]", spec.strip(), maxsplit=1)[0].lower()


def test_pyproject_excludes_test_dependencies_from_runtime():
    data = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    base = {_pkg_name(s) for s in data["project"]["dependencies"]}
    opt = data["project"]["optional-dependencies"]
    test_deps = {_pkg_name(s) for s in opt["test"]}
    dev_deps = {_pkg_name(s) for s in opt["dev"]}
    s3_deps = {_pkg_name(s) for s in opt["s3"]}

    for test_only in ("pytest", "pytest-cov", "fakeredis", "respx", "aiosmtpd"):
        assert test_only not in base, f"{test_only} must not be in production base dependencies"
        assert test_only in test_deps, f"{test_only} missing from optional-dependencies.test"
        assert test_only in dev_deps, f"{test_only} missing from optional-dependencies.dev"

    assert {"pyyaml", "jsonschema"} <= base
    assert "boto3" in s3_deps and "boto3" in dev_deps


def test_dockerfiles_use_clean_multi_stage_builds():
    root_df = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim AS py-builder" in root_df
    assert "FROM python:3.12-slim AS lite" in root_df
    assert "FROM lite AS full" in root_df

    lite_block = root_df.split("FROM python:3.12-slim AS lite", 1)[1].split("FROM lite AS full", 1)[0]
    full_block = root_df.split("FROM lite AS full", 1)[1]
    assert "STUDIO_ENABLE_CODE_NODES=0" in lite_block
    assert "COPY --from=deno" not in lite_block
    assert "COPY --from=deno" in full_block
    assert "STUDIO_ENABLE_CODE_NODES=1" in full_block

    backend_df = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim AS builder" in backend_df
    runtime_block = backend_df.split("FROM python:3.12-slim\n", 1)[1]
    assert "curl" not in runtime_block
    assert 'PATH="/opt/venv/bin:$PATH"' in runtime_block


def test_workflows_cover_lite_image_and_s3_test_extras():
    image_wf = yaml.safe_load((ROOT / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8"))
    test_steps = image_wf["jobs"]["test"]["steps"]
    lite_builds = [s for s in test_steps if isinstance(s, dict) and s.get("with", {}).get("target") == "lite"]
    assert lite_builds and lite_builds[0]["with"]["tags"] == "superstep-lite:ci"
    trivy_refs = [s.get("with", {}).get("image-ref") for s in test_steps if isinstance(s, dict)]
    assert "superstep-lite:ci" in trivy_refs

    publish_matrix = image_wf["jobs"]["publish"]["strategy"]["matrix"]["image"]
    assert any(item.get("suffix") == "-lite" and item.get("target") == "lite" for item in publish_matrix)

    ci_wf = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    s3_runs = [s.get("run", "") for s in ci_wf["jobs"]["attachment-s3"]["steps"] if isinstance(s, dict)]
    assert any(".[s3,test]" in cmd or ".[s3,dev]" in cmd for cmd in s3_runs)
