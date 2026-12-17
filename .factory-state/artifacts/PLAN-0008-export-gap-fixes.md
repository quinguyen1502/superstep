# Plan

- Plan ID: PLAN-0008
- Project: superstep
- Status: Completed — Owner-authorised implementation (TASK-0263 through TASK-0265 done; released in 0.12.0). The owner declined cross-language code nodes on 2026-11-07. Accepted follow-ups were completed in REQ-0089 and REQ-0090.
- Created/Updated: 2026-11-07
- Related: REQ-0088, DEC-0087

| Task | Purpose | Size |
| --- | --- | --- |
| TASK-0263 | service stubs fail fast in live runs; missing targets fail when reached; docs | S |
| TASK-0264 | export LLM model fallback (Python + TypeScript), executed tests | M |
| TASK-0265 | HTTP Tool safeguards and idempotency in exports, executed tests | M |

One PR per task, merged only with all required CI green. Edits stay outside browser export code paths to avoid collision with TASK-0261/0262.
