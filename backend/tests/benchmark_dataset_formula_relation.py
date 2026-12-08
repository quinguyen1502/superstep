"""Opt-in performance probe. Run with pytest -s against disposable test databases."""

import json
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from statistics import median
from time import perf_counter

from sqlalchemy import event, insert as bulk_insert

from app.models.dataset import DatasetRelationEdge, DatasetRow
from app.repositories.datasets import DatasetRepository
from test_dataset_formula_persistence import BASE_COLUMNS, add, column, formula
from test_dataset_relations import base, link_column
from test_dataset_rows import call
from test_datasets import client, create  # noqa: F401
from test_identity_migration import db  # noqa: F401


def row_id(index):
    return f"{index + 1:032x}"


def seed_rows(db, dataset, size, values):
    with db.session() as session:
        for offset in range(0, size, 500):
            session.execute(bulk_insert(DatasetRow), [
                {"dataset_id": dataset["id"], "id": row_id(index), "values": values(index),
                 "revision": 1, "created": 1 + index, "updated": 1 + index}
                for index in range(offset, min(offset + 500, size))
            ])
        session.commit()


def timed(operation, index=0):
    start = perf_counter()
    result = operation(index)
    return (perf_counter() - start) * 1000, result


def stats(durations):
    return {"median_ms": round(median(durations), 2),
            "p95_ms": round(sorted(durations)[ceil(len(durations) * .95) - 1], 2),
            "max_ms": round(max(durations), 2)}


def page_stats(operation, samples=20):
    first = operation(0)
    assert len(first) == 50
    return stats([timed(operation)[0] for _ in range(samples)])


def concurrent_stats(operation):
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(lambda index: timed(operation, index + 100), range(20)))
    return {**stats([elapsed for elapsed, _ in results]), "total_ms": round((perf_counter() - start) * 1000, 2)}


def relation_query_plans(db, read_page):
    statements = []

    def capture(_connection, _cursor, sql, params, _context, _many):
        if sql.startswith("SELECT") and "dataset_relation_edges" in sql:
            statements.append((sql, params))

    event.listen(db.engine, "before_cursor_execute", capture)
    try:
        read_page(0)
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
    assert statements
    prefix = "EXPLAIN QUERY PLAN " if db.engine.dialect.name == "sqlite" else "EXPLAIN (COSTS OFF) "
    with db.engine.connect() as connection:
        return [
            [row[-1] for row in connection.exec_driver_sql(prefix + sql, params)]
            for sql, params in statements
        ]


def test_dataset_formula_relation_benchmark(client, db, monkeypatch):
    monkeypatch.setenv("STUDIO_ENABLE_DATASET_FORMULAS", "1")
    monkeypatch.setenv("STUDIO_ENABLE_DATASET_RELATIONS", "1")
    # Non-unique test rows let us batch load without measuring index construction.
    columns = [column("ticket", "text"), *BASE_COLUMNS[1:], column("scalar_cost", "number")]
    source = create(client, name="Benchmark tickets", columns=columns)
    target = create(client, name="Benchmark companies", columns=[column("name", "text")])
    maximum = create(client, name="Benchmark full table", columns=columns)
    src, tgt = base(source), base(target)
    size = 10_000

    def values(index):
        hours, rate = index % 12 + 1, 20 + index % 20
        return {"ticket": f"TK-{index}", "hours": hours, "rate": rate, "scalar_cost": hours * rate}

    seed_rows(db, source, size, values)
    seed_rows(db, target, size, lambda index: {"name": f"Company {index:05}"})
    seed_rows(db, maximum, 25_000, values)

    def page(field):
        return call(client, "POST", f"{src}/rows/query", body={
            "limit": 50, "fields": ["ticket", field], "sorts": [{"field": field, "descending": True}],
            "filters": [{"field": field, "op": "gte", "value": 200}],
        })["items"]

    results = {"database": db.engine.dialect.name}
    results["scalar_page_50"] = page_stats(lambda _: page("scalar_cost"))
    results["scalar_20_writes_4_workers"] = concurrent_stats(lambda index: call(
        client, "PATCH", f"{src}/rows/{row_id(index)}", body={"revision": 1, "values": {"ticket": f"Edited-{index}"}},
    ))

    definition = formula("cost", "[hours] * [rate]")
    lock = DatasetRepository.lock
    lock_durations = []

    def record_lock(repository, session, uid, dataset_id, revision, *, advance=False):
        lock(repository, session, uid, dataset_id, revision, advance=advance)
        if advance:
            acquired = perf_counter()
            event.listen(session, "after_commit", lambda _: lock_durations.append((perf_counter() - acquired) * 1000), once=True)

    with monkeypatch.context() as instrumented:
        instrumented.setattr(DatasetRepository, "lock", record_lock)
        for dataset, count in ((source, size), (maximum, 25_000)):
            duration, schema = timed(lambda _: add(client, base(dataset), definition))
            assert schema["revision"] == 2
            last = call(client, "GET", f"{base(dataset)}/rows/{row_id(count - 1)}")
            assert last["values"]["cost"] == values(count - 1)["scalar_cost"]
            results[f"formula_backfill_{count}_ms"] = round(duration, 2)
            results[f"formula_lock_{count}_ms"] = round(lock_durations.pop(), 2)

    assert [row["id"] for row in page("scalar_cost")] == [row["id"] for row in page("cost")]
    results["formula_page_50"] = page_stats(lambda _: page("cost"))
    schema = add(client, src, link_column(target["id"]), revision=2)
    with db.session() as session:
        for offset in range(0, size, 500):
            session.execute(bulk_insert(DatasetRelationEdge), [
                {"source_dataset_id": source["id"], "source_row_id": row_id(index), "field": "company",
                 "target_dataset_id": target["id"], "target_row_id": row_id(index)}
                for index in range(offset, offset + 500)
            ])
        session.commit()

    def read_relation_page(_):
        return call(client, "POST", f"{src}/rows/query", body={
            "limit": 50, "fields": ["ticket", "cost", "company"], "filters": [{"field": "company", "op": "not_null"}],
        })["items"]

    results["relation_page_50"] = page_stats(read_relation_page, samples=60)
    results["relation_query_plans"] = relation_query_plans(db, read_relation_page)
    ids = "&".join(f"row_ids={row_id(index)}" for index in range(50))
    results["resolve_50_labels"] = page_stats(lambda _: call(
        client, "GET", f"{src}/columns/company/relation/rows?schema_revision={schema['revision']}&limit=50&{ids}",
    )["items"])
    results["relation_20_writes_4_workers"] = concurrent_stats(lambda index: call(
        client, "PUT", f"{src}/rows/{row_id(index)}/relations/company",
        body={"revision": 3, "schema_revision": schema["revision"], "target_row_id": row_id(0)},
    ))
    assert call(client, "GET", f"{tgt}/rows/{row_id(0)}")["id"] == row_id(0)
    print(json.dumps(results, sort_keys=True))
