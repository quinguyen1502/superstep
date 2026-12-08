# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0366
- Task ID: TASK-0377
- QA Owner: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: local acceptance passed

## Acceptance Coverage

- Connected tests cover wrong schema, missing or wrong target token, unknown row, link insertion, no-op upsert, replacement, unlink, identity filters, receipt replay and conflict, and identifiers-only responses.
- SQLite and PostgreSQL tests cover token rotate/revoke before the lock, workflow grant changes, target deletion racing a link, absence of leaked labels or tokens, and atomic rollback with no failed receipt.
- Workflow tests cover source-only denial, target read grant, dry-run projection without persistence, Agent read projection and Agent write restriction.
- CSV tests check explicit mapping, inferred mapping exclusion, invalid row IDs and atomic import. Playwright exercises the explicit mapping in Studio and the Dataset node's target row ID input and grant hint.
- Python and TypeScript SDK tests check per-call credential serialization and absence from subsequent reads. Generated OpenAPI marks the target token write-only. Spec parity covers the new field and credential models.

## Results

- Focused backend matrix passed 134 cases using SQLite and PostgreSQL 17.12 with Redis 7.2.5. The suite covered Relation, Connected, CSV, runtime, sharing, live updates, public OpenAPI, envelopes and layer boundaries.
- Production build, workspace lint, 331 JavaScript tests and 269 Python SDK tests passed. The Python SDK suite reported 10 skips. TypeScript SDK typecheck, generated public OpenAPI and SDK schema checks, strict EN/VI handbook builds and image checks passed.
- Nine Playwright cases passed in the running app. Screenshots capture the light Dataset node mapping and dark CSV mapping. Frontend review checked shared controls, theme tokens and translated labels.

## Gaps And Follow-Up

- The server preview flag remains off by default. The operation uses the existing Studio edge schema.
- Portable deployment binding resolution and standalone storage remain in the approved plan.

## QA Decision

Local acceptance and all 25 CI checks on reviewed head 093c129d passed. The owner approved merge. Re-run the required checks on the final PR head before merging.
