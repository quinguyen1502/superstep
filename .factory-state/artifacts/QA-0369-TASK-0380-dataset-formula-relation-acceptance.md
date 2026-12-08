# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0369
- Task ID: TASK-0380
- QA Owner: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: local acceptance passed

## Acceptance Coverage

- The team-owned Support tickets and Companies fixture runs on SQLite and PostgreSQL for Python and TypeScript. It verifies Formula backfill, a row input edit, renamed target label, combined filters and sum, Viewer CSV, unauthorized editing, a missing target grant, a real workflow write, a connected ZIP replay, standalone ZIP setup with explicit snapshots, and linked target protection.
- Existing tests exercise upgrade and downgrade from the pre-feature schemas on both databases, authoring flags off, legacy clients, Formula batch and undo, CSV atomicity, token rotation, revoked grants and concurrent target deletion.
- Playwright exercises the Formula editor and grid, Vietnamese Relation configuration at 390 px, keyboard-driven Relation picker, Viewer and stale label states, workflow and CSV mappings and the project download. Evidence includes `formula-studio-rows.png`, `formula-studio-mobile-dark.png`, `relation-schema-mobile-dark.png` and `relation-picker-dark.png`.

## Results

- Backend matrix passed 172 cases on SQLite 3.53.4 and PostgreSQL 17.12 with Redis 7.2.5 and Deno-backed TypeScript runs.
- Studio Playwright passed nine cases. Both handbook locales passed strict build, page parity and asset checks. The generated public OpenAPI contract was current.
- The benchmark passed on both databases and uses a 10,000-row source, 10,000 targets and a separate 25,000-row backfill. It times 60 Relation page requests, 20 repetitions of each other read, and 20 writes from four workers. Database loading runs outside the timed operations. From the repository root, use a backend test virtualenv and run the following from `backend`.

  ```bash
  python -m pytest -q -s tests/benchmark_dataset_formula_relation.py
  ```

  Set `TEST_DATABASE_URL` to a disposable PostgreSQL test server with database creation rights to include PostgreSQL. Set `REDIS_URL` to the isolated test worker instance when available.

| Measurement | SQLite | PostgreSQL |
| --- | ---: | ---: |
| 50 rows, filtered and sorted scalar p95 | 72.31 ms | 23.35 ms |
| 50 rows, same Formula values p95 | 100.78 ms | 22.07 ms |
| 50 linked rows with filtered total, median / p95 / max | 20.66 / 31.01 / 139.62 ms | 108.18 / 172.65 / 236.48 ms |
| Resolve 50 labels p95 | 9.12 ms | 23.27 ms |
| Scalar writes with four workers p95 | 147.80 ms | 104.88 ms |
| Relation writes with four workers p95 | 125.15 ms | 131.49 ms |
| 10,000-row Formula lock time | 1.04 s | 1.59 s |
| 25,000-row Formula lock time | 2.15 s | 3.83 s |

The timed lock begins when the writer update succeeds and ends after commit. The two query shapes use the same scalar result values. Both databases used the Relation edge indexes. PostgreSQL's source and field index appears in the revised filter plan. In the previous local sample, PostgreSQL Relation paging measured 49.77 ms median and 7,852.36 ms p95. The new predicate trades a slower median in that sample for a much shorter tail. Local baseline timings also varied between runs. These measurements do not establish staging or production performance.

## Rollout And Rollback

- Keep Formula and Relation authoring opt-in. After the TypeScript and acceptance PRs land, rehearse backup and restore in staging and run the same benchmark with representative data. Proposed staging targets are 250 ms p95 for a 50-row query, 75 ms p95 for 50 labels, 300 ms p95 for the tested four-writer workload and a six-second maximum backfill lock at 25,000 rows. Ask the owner to agree on the budgets before default enablement.
- Start with a staging environment or one selected deployment using the API and worker preview settings. Track query latency and write contention while operators validate export setup and permissions.
- For a preview rollback on the same build, remove the flags and restart API and workers. Existing Formula values still recompute. Existing Relation IDs remain readable and Studio can unlink them. For an older writer or schema downgrade, freeze writes to affected data and use the verified pre-enable backup, or export and remove incompatible definitions before downgrading.

## QA Decision

Local acceptance passed, followed by 22 CI checks on the stacked draft and 25 CI checks on rebased head 164e819a. The owner approved merge. Re-run the required checks on the final PR head. Staging performance, backup rehearsal and approval for default enablement remain open.
