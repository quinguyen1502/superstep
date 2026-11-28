import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select

from app.api import deps
from app.core.errors import AppError
from app.models import AuditEvent, DatasetWriteReceipt, Workflow
from app.models.dataset import DatasetRelationEdge, DatasetRow
from app.repositories.dataset_rows import DatasetRowRepository
from test_dataset_connected import post, token
from test_dataset_relations import base, column, enabled, link_column  # noqa: F401
from test_dataset_rows import call, insert
from test_datasets import auth, client, create, error  # noqa: F401
from test_identity_migration import db  # noqa: F401


@pytest.fixture
def scene(client, enabled):
    target = create(client, name="Runtime companies", columns=[column("name")])
    source = create(client, name="Runtime tickets", columns=[
        column("ticket", unique=True, required=True), column("note"), link_column(target["id"]),
    ])
    first = insert(client, f"{base(target)}/rows", name="Private display label")
    second = insert(client, f"{base(target)}/rows", name="Another company")
    return source, target, first, second


def request(source, operation, arguments, *, op=None, fields=("ticket", "company"), credentials=()):
    columns = [{key: value for key, value in item.items() if key != "label"} for item in source["columns"]]
    return {"version": 1, "operation": operation, "columns": columns, "fields": list(fields),
            "arguments": arguments, **({"operation_id": op} if op else {}),
            **({"relation_credentials": list(credentials)} if credentials else {})}


def result(response):
    assert response.status_code == 200, response.text
    assert "Private display label" not in response.text
    return response.json()["data"]


def credential(dataset, issued):
    return {"dataset_id": dataset["id"], "token": issued["token"]}


def test_connected_link_revision_projection_and_receipt(client, db, scene):
    source, target, first, second = scene
    origin, dest = base(source), base(target)
    writer = token(client, origin)["token"]
    target_read = token(client, dest, "read")
    capability = [credential(target, target_read)]

    def upsert(link, op, *, credentials=capability):
        return request(source, "upsert_row", {"key": "ticket", "values": {"ticket": "A", "company": link}},
                       op=op, credentials=credentials)

    missing = post(client, origin, writer, upsert(first["id"], "link", credentials=()))
    error(missing, 404, "DATASET_RELATION_TARGET_INVALID")
    wrong = post(client, origin, writer, upsert(second["id"], "link", credentials=[{"dataset_id": target["id"], "token": writer}]))
    assert missing.json()["error"] == wrong.json()["error"]
    error(post(client, origin, writer, upsert("f" * 32, "link")), 404, "DATASET_RELATION_TARGET_INVALID")
    initial = call(client, "GET", f"{origin}/revisions")
    assert not call(client, "POST", f"{origin}/rows/query", body={})["items"]

    first_request = upsert(first["id"], "link")
    linked = result(post(client, origin, writer, first_request))
    row = linked["row"]
    assert linked["inserted"] and row["revision"] == 1
    assert row["values"] == {"ticket": "A", "company": first["id"]}
    assert result(post(client, origin, writer, first_request)) == linked
    assert result(post(client, origin, writer, upsert(first["id"], "noop")))["row"]["revision"] == 1
    assert result(post(client, origin, writer, upsert(second["id"], "replace")))["row"]["revision"] == 2
    assert result(post(client, origin, writer, first_request))["row"]["values"]["company"] == second["id"]
    error(post(client, origin, writer, upsert(first["id"], "replace")), 409, "DATASET_RECEIPT_CONFLICT")

    page = request(source, "find_rows", {"filters": [{"field": "company", "op": "eq", "value": second["id"]}]})
    assert [item["id"] for item in result(post(client, origin, writer, page))["items"]] == [row["id"]]
    wrong_schema = {**page, "columns": [*page["columns"][:-1], {**page["columns"][-1],
                      "relation": {"target_dataset_id": "e" * 32, "display_key": "name"}}]}
    error(post(client, origin, writer, wrong_schema), 409, "DATASET_BINDING_SCHEMA_MISMATCH")
    assert result(post(client, origin, writer, upsert(None, "clear")))["row"]["revision"] == 3
    assert call(client, "GET", f"{origin}/revisions")["data_revision"] == initial["data_revision"] + 3
    assert not result(post(client, origin, writer, page))["items"]
    with db.session() as session:
        assert "company" not in session.get(DatasetRow, (source["id"], row["id"])).values
        assert not session.scalars(select(DatasetRelationEdge)).all()
        receipts = list(session.scalars(select(DatasetWriteReceipt)))
        assert len(receipts) == 4
        assert all(set(receipt.result) == {"row_id", "revision", "inserted"} for receipt in receipts)
        audits = list(session.scalars(select(AuditEvent).where(AuditEvent.target_id == source["id"])))
        assert all(target_read["token"] not in json.dumps(event.details) for event in audits)


@pytest.mark.parametrize("change", ["rotate", "revoke"])
def test_connected_rechecks_target_capability_under_dataset_lock(client, db, scene, monkeypatch, change):
    source, target, first, _ = scene
    origin, dest = base(source), base(target)
    writer = token(client, origin, "write")["token"]
    target_token = token(client, dest, "read")
    path = f"{dest}/access/tokens/{target_token['id']}"
    payload = request(source, "insert_row", {"values": {"ticket": "A", "company": first["id"]}},
                      op="write", fields=(), credentials=[credential(target, target_token)])
    original = DatasetRowRepository._lock_relation_write
    replacement = None

    def after_admission(repo, *args):
        nonlocal replacement
        if change == "rotate":
            replacement = call(client, "POST", f"{path}/rotate")
        else:
            call(client, "DELETE", path)
        return original(repo, *args)

    with monkeypatch.context() as changed:
        changed.setattr(DatasetRowRepository, "_lock_relation_write", after_admission)
        response = post(client, origin, writer, payload)
    error(response, 404, "DATASET_RELATION_TARGET_INVALID")
    assert target_token["token"] not in response.text
    with db.session() as session:
        assert not session.scalars(select(DatasetWriteReceipt)).all()
        assert not session.scalars(select(DatasetRelationEdge)).all()
    retry = {**payload, "relation_credentials": [credential(target, replacement or token(client, dest, "read"))]}
    assert set(result(post(client, origin, writer, retry))["row"]) == {"id", "revision"}
    error(post(client, origin, writer, {**retry, "fields": ["company"]}), 403, "DATASET_GRANT_DENIED")


def test_workflow_target_grant_preview_and_agent_boundary(client, db, scene, monkeypatch):
    source, target, first, _ = scene
    wid = "relation-flow"
    with db.session() as session:
        session.add(Workflow(id=wid, name="Relations", owner="owner"))
        session.commit()
    origin = base(source)
    grant = f"{base(target)}/access/grants/{wid}"
    call(client, "PUT", f"{origin}/access/grants/{wid}", body={"permission": "read_write"})
    service = deps.run_service().dataset_runtime
    args = {"key": "ticket", "values": {"ticket": "A", "company": first["id"]}}
    node = {"dataset_id": source["id"], "operation": "upsert_row", "fields": ["company"], "arguments": args}

    def execute(binding=node, arguments=args, *, dry_run=False, op="write"):
        return service.execute(
            actor="owner", workflow_id=wid, root_workflow_id=wid, run_id="relation-run",
            fence=None, public=False, unsaved=False, dry_run=dry_run, operation_id=op,
            binding=binding, arguments=arguments,
        )

    for permission in (None, "write"):
        if permission:
            call(client, "PUT", grant, body={"permission": permission})
        with pytest.raises(AppError) as denied:
            execute(dry_run=permission is not None)
        assert denied.value.code == "DATASET_GRANT_DENIED"
    call(client, "PUT", grant, body={"permission": "read"})
    assert execute(dry_run=True)["row"]["values"] == {"company": first["id"]}
    assert not call(client, "POST", f"{origin}/rows/query", body={})["items"]
    linked = execute()
    assert linked["row"]["values"] == {"company": first["id"]}
    assert execute() == linked

    read = {"filters": [{"field": "company", "op": "eq", "value": first["id"]}]}
    agent = {**node, "operation": "find_rows", "arguments": read, "filter_ops": {"company": ["eq"]}}
    assert execute(agent, read)["items"][0]["values"] == {"company": first["id"]}
    with pytest.raises(AppError) as readonly:
        execute({**node, "filter_ops": {}, "operations": ["upsert_row"]}, op="agent")
    assert readonly.value.code == "DATASET_COLUMN_READ_ONLY"

    original = DatasetRowRepository._lock_relation_write
    def after_admission(repo, *parameters):
        call(client, "DELETE", grant)
        return original(repo, *parameters)

    with monkeypatch.context() as revoked:
        revoked.setattr(DatasetRowRepository, "_lock_relation_write", after_admission)
        with pytest.raises(AppError) as denied:
            execute(arguments={**args, "values": {"ticket": "A", "company": None}}, op="clear")
    assert denied.value.code == "DATASET_GRANT_DENIED"
    assert call(client, "GET", f"{origin}/rows/{linked['row']['id']}")["values"]["company"] == first["id"]


def test_explicit_csv_links_are_validated_and_atomic(client, scene):
    source, _, first, _ = scene
    origin = base(source)
    raw = {"dataset_id": source["id"], "schema_revision": source["revision"],
           "text": f"Ticket,Company\nA,{first['id']}\nB,{'e' * 32}\n"}
    preview, import_path = "/api/datasets/csv/preview", "/api/datasets/csv/import"
    assert call(client, "POST", preview, body=raw)["mapping"] == ["ticket", None]
    mapped = {**raw, "mapping": ["ticket", "company"]}
    proof = call(client, "POST", preview, body=mapped)
    assert proof["invalid_rows"] == 1
    assert [(item["row"], item["field"], item["error"]["code"]) for item in proof["issues"]] == [
        (3, "company", "DATASET_RELATION_TARGET_INVALID"),
    ]
    error(client.post(import_path, headers=auth("owner"), json=mapped), 400, "DATASET_CSV_ROWS_INVALID")
    assert not call(client, "POST", f"{origin}/rows/query", body={})["items"]
    assert call(client, "POST", import_path, body={**mapped, "text": f"Ticket,Company\nA,{first['id']}\n"})["imported"] == 1
    assert call(client, "POST", f"{origin}/rows/query", body={})["items"][0]["values"]["company"] == first["id"]


def test_connected_write_and_target_delete_are_serialized(client, scene):
    source, target, first, _ = scene
    origin, dest = base(source), base(target)
    writer = token(client, origin)["token"]
    payload = request(source, "insert_row", {"values": {"ticket": "A", "company": first["id"]}},
                      op="race", credentials=[credential(target, token(client, dest, "read"))])
    start = Barrier(2)

    def link():
        start.wait()
        return post(client, origin, writer, payload)

    def remove():
        start.wait()
        return client.delete(f"{dest}/rows/{first['id']}?revision=1", headers=auth("owner"))

    with ThreadPoolExecutor(max_workers=2) as workers:
        linked, removed = [future.result() for future in (workers.submit(link), workers.submit(remove))]
    if linked.status_code == 200:
        error(removed, 409, "DATASET_RELATION_REFERENCED")
    else:
        error(linked, 404, "DATASET_RELATION_TARGET_INVALID")
        assert removed.status_code == 200
        assert not call(client, "POST", f"{origin}/rows/query", body={})["items"]
