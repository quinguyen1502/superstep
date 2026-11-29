import json
import runpy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from test_dataset_connected import token
from test_dataset_export_snapshot import download, unzip
from test_dataset_project_export import target  # noqa: F401
from test_dataset_python_standalone import _attempt, configure, run_cli
from test_dataset_relation_runtime import scene  # noqa: F401
from test_dataset_relations import base, enabled, link_body, link_column, relation_path  # noqa: F401
from test_dataset_rows import call as api, insert
from test_dataset_runtime import save
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401
from test_python_export import E, F, N


def source_workflow(client, source):
    nodes = [N("start", "start"), N("write", "dataset", label="Link a company",
             dataset_id=source["id"], operation="upsert_row", fields=["ticket", "company"], output_field="written",
             arguments={"key": "ticket", "values": {"ticket": "Example", "company": "{{state.company_id}}"}}), N("end", "end")]
    return save(client, {"name": "Relation export", "nodes": nodes,
                         "state": [F("company_id"), F("written", "object")],
                         "edges": [E(left["id"], right["id"]) for left, right in zip(nodes, nodes[1:])]})


def extracted(client, wid, root, **params):
    files = unzip(download(client, wid, **params), root)
    return next(root.rglob("agent.py")), files


def local_bindings(monkeypatch, db, tmp_path):
    settings = configure(monkeypatch, db, tmp_path)
    configure(monkeypatch, db, tmp_path, "DATASET_2")
    monkeypatch.setenv("DATASET_2_ID", "companies")
    return [f"DATASET_1:{settings['BACKEND']}", f"DATASET_2:{settings['BACKEND']}"]


def test_python_export_connected_resolves_portable_target_and_scopes_secret(client, scene, target, tmp_path, monkeypatch):
    source, company, first, _ = scene
    wid = source_workflow(client, source)
    url, requests = target
    writer = token(client, base(source))["token"]
    reader = token(client, base(company), "read")["token"]
    script, files = extracted(client, wid, tmp_path)
    contents = b"".join(files.values())
    assert all(value.encode() not in contents for value in (source["id"], company["id"], writer, reader, first["id"]))
    manifest = json.loads(next(value for name, value in files.items() if name.endswith("/datasets.json")))
    origin, destination = manifest["bindings"]
    assert origin["operations"] == ["upsert_row"] and destination["name"] == "DATASET_2"
    link = next(column["relation"] for column in origin["columns"] if column["kind"] == "relation")
    assert link == {"target_binding": "DATASET_2", "display_key": "name"}
    assert "DATASET_2_API_TOKEN=" in (script.parent / ".env.example").read_text()
    for alias, dataset, secret in (("DATASET_1", source, writer), ("DATASET_2", company, reader)):
        for setting, value in {"BACKEND": "superstep", "ID": dataset["id"], "API_TOKEN": secret, "API_URL": url}.items():
            monkeypatch.setenv(f"{alias}_{setting}", value)
    runtime = runpy.run_path(str(script))
    call = runtime["dataset_call"]
    values = {"key": "ticket", "values": {"ticket": "T1", "company": first["id"]}}
    monkeypatch.setenv("DATASET_2_API_URL", url + "/different-instance")
    with pytest.raises(RuntimeError, match="DATASET_BINDING_INVALID.*DATASET_2"):
        runtime["setup_datasets"](create=True)
    with pytest.raises(RuntimeError, match="DATASET_BINDING_INVALID.*DATASET_2"):
        call("DATASET_1", "upsert_row", ["company"], values, "link")
    assert not requests
    monkeypatch.setenv("DATASET_2_API_URL", url)
    monkeypatch.delenv("DATASET_2_API_TOKEN")
    with pytest.raises(RuntimeError, match="DATASET_BINDING_MISSING.*DATASET_2"):
        call("DATASET_1", "upsert_row", ["company"], values, "link")
    monkeypatch.setenv("DATASET_2_API_TOKEN", reader)
    linked = call("DATASET_1", "upsert_row", ["company"], values, "link")
    assert linked["row"]["values"] == {"company": first["id"]}
    assert len(requests) == 2 and requests[0] == requests[1]
    assert requests[0]["relation_credentials"] == [{"dataset_id": company["id"], "token": reader}]
    assert next(column["relation"] for column in requests[0]["columns"] if column["kind"] == "relation") == {
        "target_dataset_id": company["id"], "display_key": "name",
    }
    monkeypatch.delenv("DATASET_2_API_TOKEN")
    found = call("DATASET_1", "find_rows", ["company"], {"filters": [{"field": "company", "op": "eq", "value": first["id"]}]})
    assert [item["id"] for item in found["items"]] == [linked["row"]["id"]]
    assert "relation_credentials" not in requests[-1]
    assert "Private display label" not in json.dumps(found)


def test_standalone_relation_writes_and_target_delete_are_atomic(client, db, scene, tmp_path, monkeypatch):
    source, _, _, _ = scene
    wid = source_workflow(client, source)
    choices = local_bindings(monkeypatch, db, tmp_path)
    script, _ = extracted(client, wid, tmp_path / "project", backend=choices)
    backend = db.engine.dialect.name
    with monkeypatch.context() as altered:
        if backend == "sqlite":
            altered.setenv("DATASET_2_SQLITE_PATH", str(tmp_path / "other.sqlite"))
        else:
            altered.setenv("DATASET_2_POSTGRES_DSN", db.engine.url.set(database="other_database").render_as_string(hide_password=False))
        rejected = run_cli(script, "--setup-datasets")
        assert rejected.returncode != 0 and "DATASET_BINDING_INVALID: setting=DATASET_2" in rejected.stderr
    ready = run_cli(script, "--setup-datasets")
    assert ready.returncode == 0, ready.stderr
    call = runpy.run_path(str(script))["dataset_call"]

    def company(name):
        return call("DATASET_2", "insert_row", ["name"], {"values": {"name": name}}, f"insert-{name}")["row"]["id"]

    def upsert(ticket, company_id, op, fields=("ticket", "company")):
        return call("DATASET_1", "upsert_row", list(fields), {"key": "ticket",
                    "values": {"ticket": ticket, "company": company_id}}, op)

    def delete(company_id, op):
        return call("DATASET_2", "delete_row", ["name"], {"row_id": company_id}, op)

    first, second = company("first"), company("second")
    with pytest.raises(RuntimeError, match="DATASET_RELATION_TARGET_INVALID"):
        upsert("T1", "f" * 32, "first-link")
    linked = upsert("T1", first, "first-link")
    assert linked["inserted"] and linked["row"]["values"] == {"company": first, "ticket": "T1"}
    assert upsert("T1", first, "first-link") == linked
    assert upsert("T1", first, "no-op")["row"]["revision"] == 1
    with pytest.raises(RuntimeError, match="DATASET_RELATION_REFERENCED"):
        delete(first, "clean-up")
    assert upsert("T1", second, "replace", ())["row"] == {"id": linked["row"]["id"], "revision": 2}
    assert delete(first, "clean-up")["deleted"]
    assert upsert("T1", first, "first-link")["row"]["values"]["company"] == second
    assert upsert("T1", None, "clear")["row"]["revision"] == 3
    page = call("DATASET_1", "find_rows", ["ticket", "company"], {"filters": [{"field": "company", "op": "is_null"}]})
    assert [item["values"] for item in page["items"]] == [{"ticket": "T1", "company": None}]
    totals = call("DATASET_1", "aggregate_rows", ["company"], {"summaries": {"company": "empty_count"}})
    assert totals["groups"] == [{"group": None, "total": 1, "values": {"company": 1}}]

    gate = Barrier(2)

    def race(function, *args):
        gate.wait(timeout=10)
        return _attempt(function, *args)

    with ThreadPoolExecutor(max_workers=2) as workers:
        link = workers.submit(race, upsert, "T2", second, "racing-link")
        removal = workers.submit(race, delete, second, "racing-delete")
        linked, deleted = link.result(), removal.result()
    if isinstance(linked, dict):
        assert linked["row"]["values"]["company"] == second
        assert deleted == "DATASET_RELATION_REFERENCED"
    else:
        assert linked == "DATASET_RELATION_TARGET_INVALID" and deleted["deleted"]


def test_standalone_relation_snapshot_requires_separate_consent_and_rolls_back(client, db, scene, tmp_path, monkeypatch):
    source, company, first, _ = scene
    ticket = insert(client, f"{base(source)}/rows", ticket="Existing ticket")
    api(client, "PUT", relation_path(source, ticket), body=link_body(source, ticket, first["id"]))
    reverse = api(client, "POST", f"{base(company)}/columns",
                  body={"column": link_column(source["id"], display="ticket"), "revision": company["revision"]}, status=201)
    api(client, "PUT", relation_path(company, first),
        body=link_body({"revision": reverse["revision"]}, first, ticket["id"]))
    wid = source_workflow(client, source)
    choices = local_bindings(monkeypatch, db, tmp_path)
    error(client.get(f"/api/workflows/{wid}/export/python/project", headers=auth("owner"),
                     params={"backend": choices[0]}), 400, "DATASET_BINDING_INVALID")
    script, files = extracted(client, wid, tmp_path / "source-only", backend=choices, snapshot="DATASET_1")
    document = json.loads(next(value for name, value in files.items() if name.endswith("/dataset-snapshots.json")))
    assert [export["binding"] for export in document["snapshots"]] == ["DATASET_1"]
    assert document["snapshots"][0]["rows"][0]["values"]["company"] == first["id"]
    assert b"Private display label" not in b"".join(files.values())

    path = script.parent / "dataset-snapshots.json"
    partial = path.read_text()
    path.unlink()
    # Establish empty storage to observe any partial row imports.
    ready = run_cli(script, "--setup-datasets")
    assert ready.returncode == 0, ready.stderr
    runtime = runpy.run_path(str(script))
    path.write_text(partial)
    with pytest.raises(RuntimeError, match="DATASET_RELATION_TARGET_INVALID"):
        runtime["setup_datasets"](create=True)
    for binding, field in (("DATASET_1", "ticket"), ("DATASET_2", "name")):
        assert runtime["dataset_call"](binding, "find_rows", [field], {})["items"] == []

    complete, _ = extracted(client, wid, tmp_path / "complete", backend=choices, snapshot=["DATASET_1", "DATASET_2"])
    ready = run_cli(complete, "--setup-datasets")
    assert ready.returncode == 0, ready.stderr
    call = runpy.run_path(str(complete))["dataset_call"]
    assert call("DATASET_1", "get_row", ["company"], {"row_id": ticket["id"]})["values"] == {"company": first["id"]}
    assert call("DATASET_2", "get_row", ["company"], {"row_id": first["id"]})["values"] == {"company": ticket["id"]}
    repeated = run_cli(complete, "--setup-datasets")
    assert repeated.returncode == 0, repeated.stderr
    assert len(call("DATASET_1", "find_rows", ["company"], {})["items"]) == 1
