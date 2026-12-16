# Review

## Metadata

- Project: superstep
- Review ID: REV-0400
- Task ID: TASK-0411
- Reviewer: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-16
- Updated: 2026-12-16
- Outcome: approved

## Review Scope

`factory/task-0411-http-pool-executor-tuning` against `origin/develop` (`d0ebbe2b`):
- HTTP Tool pooling, SSLContext cache & literal-IP SSRF fast path: `backend/app/engine/nodes.py`, `backend/app/core/net.py`.
- Event loop default executor tuning: `backend/app/main.py`.
- Zero-hop in-memory RunBus cleanup: `backend/app/services/run_bus.py`, `backend/app/services/run_execution.py`.
- Tests & Changelog: `backend/tests/test_async_concurrency.py`, `CHANGELOG.md`.

## Reference Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/done/TASK-0411-http-pool-executor-tuning.md`

## Findings

### Blocking

- None. Initial test run caught a non-reentrant `_pool_lock` deadlock between `_pooled_http_client()` and `_ssl_context()`; resolved immediately by separating `_ssl_lock` and verified across all suites.

### Non-Blocking

- None.

## Architecture, Concurrency & Hygiene Alignment

- **TLS SNI Isolation Without Connection Overhead**: Because `httpcore` keys pooled connections by `(scheme, ip, port)` rather than `sni_hostname`, keying `_sync_http_pools` and `_async_http_pools` clients by `sni_hostname` (`ext.get("sni_hostname", "")`, bounded to `_HTTP_POOL_MAX_HOSTS = 64`) prevents cross-hostname TLS session/SNI leakage behind shared CDN IPs while reusing persistent keep-alive connections and a single cached `_ssl_context()`.
- **Test & Monkeypatch Compatibility**: Preserves per-call `httpx.Client` / `httpx.AsyncClient` creation when monkeypatched in tests, keeps `httpx.Client.send` interception intact (`test_review_hardening.py`), skips DNS `socket.getaddrinfo` only for validated literal IP hosts, and avoids manually shutting down the loop's default executor on FastAPI lifespan exit.
- **Layer Boundaries & Line Ceilings (`DEC-0009`)**: `tests/test_layers.py` passes cleanly; all touched files remain strictly below 600 lines (`nodes.py`: 380, `run_execution.py`: 499, `test_async_concurrency.py`: 398), and `CHANGELOG.md` uses clean English with zero Factory IDs.

## Review Decision

approved
