import csv
import io

from test_dataset_connected import token
from test_dataset_formula_persistence import BASE_COLUMNS, add, formula
from test_dataset_project_export import target  # noqa: F401
from test_dataset_relation_export import extracted, local_bindings, runtime  # noqa: F401
from test_dataset_relations import base, column, link_body, link_column, relation_path
from test_dataset_rows import call, insert
from test_dataset_runtime import assert_error, dataset_node, final, grant, graph, run, save
from test_datasets import auth, client, create, error  # noqa: F401
from test_identity_migration import db  # noqa: F401
from test_typescript_export import deno_env  # noqa: F401


def test_team_tickets_use_formula_and_relation_across_surfaces(client, db, target, runtime, tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_ENABLE_DATASET_FORMULAS", "1")
    monkeypatch.setenv("STUDIO_ENABLE_DATASET_RELATIONS", "1")
    companies = create(client, name="Companies", team_id="support", columns=[column("name")])
    tickets = create(client, name="Support tickets", team_id="support", columns=BASE_COLUMNS)
    origin, destination = base(tickets), base(companies)
    company_name = "\u00c1nh D\u01b0\u01a1ng"
    renamed_company = f"{company_name} Support"
    company = insert(client, f"{destination}/rows", name=company_name)
    ticket = insert(client, f"{origin}/rows", ticket="TK-1", hours=2, rate=20)
    add(client, origin, formula("cost", "[hours] * [rate]"))
    schema = add(client, origin, link_column(companies["id"]), revision=2)
    row_url = f"{origin}/rows/{ticket['id']}"
    materialized = call(client, "GET", row_url, uid="member")
    assert materialized["values"]["cost"] == 40
    linked = call(client, "PUT", relation_path(tickets, ticket), body=link_body(schema, materialized, company["id"]))
    edited = call(client, "PATCH", row_url, body={"revision": linked["revision"], "values": {"hours": 3}})["row"]

    company_url = f"{destination}/rows/{company['id']}"
    renamed = call(client, "PATCH", company_url, body={"revision": company["revision"],
                  "values": {"name": renamed_company}})["row"]
    labels = f"{origin}/columns/company/relation/rows?schema_revision={schema['revision']}&row_ids={company['id']}"
    assert call(client, "GET", labels, uid="member")["items"] == [{"id": company["id"], "label": renamed_company}]
    error(client.get(labels, headers=auth("other")), 404, "DATASET_NOT_FOUND")
    error(client.patch(row_url, headers=auth("member"), json={"revision": edited["revision"], "values": {"hours": 9}}),
          403, "PERMISSION_DENIED")

    filters = [{"field": "company", "op": "eq", "value": company["id"]}, {"field": "cost", "op": "gte", "value": 60}]
    page = call(client, "POST", f"{origin}/rows/query", uid="member", body={"filters": filters, "fields": ["cost", "company"]})
    assert [row["values"] for row in page["items"]] == [{"cost": 60, "company": company["id"]}]
    assert call(client, "POST", f"{origin}/rows/summary", uid="member", body={
        "filters": filters, "summaries": {"cost": "sum"},
    })["values"] == {"cost": 60}
    download = client.get(f"{origin}/csv", headers=auth("member"))
    assert download.status_code == 200, download.text
    record, = csv.DictReader(io.StringIO(download.content.decode("utf-8-sig")))
    assert (float(record["Cost"]), record["Company"]) == (60, company["id"])
    assert renamed_company not in download.text

    node = dataset_node(tickets["id"], "upsert_row", {"key": "ticket", "values": {
        "ticket": "TK-1", "hours": "{{state.hours}}", "company": "{{state.company_id}}",
    }}, ["cost", "company"])
    workflow = graph("Support ticket cost and company", node)
    workflow["state"] = [{"name": key, "type": kind} for key, kind in
                         (("hours", "number"), ("company_id", "string"), ("result", "object"))]
    wid = save(client, workflow)
    call(client, "PUT", f"/api/workflows/{wid}/team-shares", body={"team_id": "support", "role": "viewer"})
    grant(client, tickets["id"], wid, "read_write")
    input_state = {"hours": 4, "company_id": company["id"]}
    request = {"workflow_id": wid, "input": input_state}
    assert_error(run(client, request), "DATASET_GRANT_DENIED")
    grant(client, companies["id"], wid, "read")
    assert final(run(client, request))["row"]["values"] == {"cost": 80, "company": company["id"]}

    url, requests = target
    for alias, dataset, secret in (("DATASET_1", tickets, token(client, origin)["token"]),
                                   ("DATASET_2", companies, token(client, destination, "read")["token"])):
        for setting, value in {"BACKEND": "superstep", "ID": dataset["id"], "API_TOKEN": secret, "API_URL": url}.items():
            monkeypatch.setenv(f"{alias}_{setting}", value)
    connected, _ = extracted(client, wid, tmp_path / "connected", runtime.language)
    connected_out = runtime.load(connected).invoke({**input_state, "hours": 5})["result"]["row"]
    assert connected_out["id"] == ticket["id"]
    assert connected_out["values"] == {"cost": 100, "company": company["id"]}
    assert len(requests) == 2 and requests[0] == requests[1]  # transport retry after the first write committed

    choices = local_bindings(monkeypatch, db, tmp_path)
    bundle, _ = extracted(client, wid, tmp_path / "standalone", runtime.language,
                           backend=choices, snapshot=["DATASET_1", "DATASET_2"])
    setup = runtime.setup_cli(bundle)
    assert setup.returncode == 0, setup.stderr
    stored = runtime.load(bundle).invoke({**input_state, "hours": 6})["result"]["row"]
    assert stored["id"] == ticket["id"] and stored["values"] == {"cost": 120, "company": company["id"]}
    live = call(client, "GET", row_url)
    assert live["values"]["cost"] == 100

    error(client.delete(f"{company_url}?revision={renamed['revision']}", headers=auth("owner")),
          409, "DATASET_RELATION_REFERENCED")
    call(client, "DELETE", f"{relation_path(tickets, ticket)}?revision={live['revision']}&schema_revision={schema['revision']}")
    assert call(client, "DELETE", f"{company_url}?revision={renamed['revision']}") == {"ok": True}
