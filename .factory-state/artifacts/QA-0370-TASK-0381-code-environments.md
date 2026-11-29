# QA for managed Code environments

## Metadata

- Project: superstep
- QA ID: QA-0370
- Task ID: TASK-0381
- QA Owner: Codex
- Updated: 2026-11-29
- Outcome: pass for local Docker preview

## Evidence

- The code environment API tests passed on SQLite and PostgreSQL 17. They cover admin and non-admin calls, build slot contention, interrupted and failed builds, preservation of ready versions, locale-ready errors, an explicit unsupported-export response, and the same image ID for the editor test and a saved run after a newer build.
- After the SQLite downgrade correction, the combined migration, Code environment, layer and envelope regression run returned 24 passed and 9 skipped. The previously failing Formula and Relation downgrade guards passed.
- Docker smoke tests built three images and ran Python openpyxl 3.1.5 with its resolved et_xmlfile 2.0.0 dependency, TypeScript npm:zod 3.25.76, and TypeScript jsr:@std/assert 1.0.14. All runs used the sandbox without runtime networking. Each image contained its install report or lockfile.
- Both opt-in Playwright scenarios passed on Docker. The browser built a Python environment with openpyxl and a TypeScript environment with both npm Zod and JSR @std/assert, selected each version in its node, tested the code, verified its exact saved environment ID, and checked the completed workflow output. The scenarios verify separate accessible labels and their order. Node settings screenshots were reviewed in light and dark themes.
- Production frontend build and lint passed, as did the frontend (191), shared React (22) and TypeScript SDK (118) unit tests. Both handbook languages built successfully with strict settings. Factory hygiene and artifact uniqueness passed.

## Residual risk

- Deployments enabling this option must keep the Docker images available by ID to their run workers and restrict registry build egress. Startup does not enable the feature automatically.
- The owner approved integration after the checks on the final pull request commit pass.
