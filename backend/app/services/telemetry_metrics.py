"""Run summary metrics, bounded telemetry labels, and OpenTelemetry metric/gauge setup."""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable, Optional

LABELS = frozenset({
    "status", "source", "workflow_id", "model", "provider", "code", "direction", "route", "method",
    "status_class", "state", "primary_provider", "fallback_provider", "kind", "transport", "runtime",
    "language", "scope", "rating",
})
ENUMS = {
    "rating": frozenset({"up", "down"}),
    "kind": frozenset({"email", "slack", "teams", "telegram", "webhook", "whatsapp"}),
    "transport": frozenset({"stdio", "http", "managed"}),
    "runtime": frozenset({"docker", "remote", "subprocess"}),
    "language": frozenset({"python", "typescript"}),
    "scope": frozenset({
        "demo", "approval_callback", "chat_trigger", "public_chat", "public_dataset", "api_trigger", "code", "pat",
        "email_node", "login", "identity_code", "other",
    }),
}
LLM_CODES = frozenset({"MODEL_NOT_FOUND"})
SNAPSHOT_TTL = 5.0
PRODUCT_TTL = 30.0
PROBE_ROUTES = frozenset({"/api/health", "/api/ready"})


def labels(**values: Any) -> dict:
    """Metric attributes restricted to LABELS; values become strings (None becomes "")."""
    out = {k: "" if v is None else str(v) for k, v in values.items() if k in LABELS}
    for k, allowed in ENUMS.items():
        if k in out and out[k] not in allowed:
            out[k] = "other"
    return out


def is_llm_code(code: Optional[str]) -> bool:
    return bool(code) and (code.startswith("PROVIDER_") or code in LLM_CODES)


def process_cpu_seconds() -> float:
    import resource
    u = resource.getrusage(resource.RUSAGE_SELF)
    return u.ru_utime + u.ru_stime


def process_rss_bytes() -> Optional[int]:
    """Resident set size from /proc (Linux); peak RSS from `resource` elsewhere."""
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError, AttributeError):
        try:
            import resource
            import sys
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            return peak if sys.platform == "darwin" else peak * 1024
        except Exception:
            return None


class _Snapshot:
    """Caches one call of `fn` for `ttl` seconds so all gauges share one probe round."""

    def __init__(self, fn: Callable[[], Optional[dict]], ttl: float = SNAPSHOT_TTL):
        self.fn, self.ttl, self.at, self.value, self._lock = fn, ttl, 0.0, None, threading.Lock()

    def get(self) -> Optional[dict]:
        with self._lock:
            if time.monotonic() - self.at >= self.ttl:
                try:
                    self.value = self.fn()
                except Exception:
                    self.value = None
                self.at = time.monotonic()
            return self.value


def summarize(events: list[dict], started: float, ended: float) -> dict:
    """Per-run summary metrics from the run's events."""
    tin = tout = errors = 0
    cost: Optional[float] = 0.0
    llm = False
    waited = waited_s(events, ended)
    for ev in events:
        if ev.get("type") == "error":
            errors += 1
        u = ev.get("usage")
        if ev.get("type") in ("node_finished", "approval_review") and u and u.get("provider") != "workflow":
            llm = True
            tin += u.get("tokens_in", 0)
            tout += u.get("tokens_out", 0)
            cost = None if cost is None or u.get("cost_usd") is None else cost + u["cost_usd"]
        e = ev.get("embedding_usage")
        if ev.get("type") == "node_finished" and e:
            tin += int(e.get("tokens_in") or 0)
            if e.get("cost_usd"):
                llm = True
                cost = None if cost is None else cost + e["cost_usd"]
    return {
        "duration_ms": round(max(0.0, ended - started - waited) * 1000, 2),
        "tokens_in": tin,
        "tokens_out": tout,
        "cost_usd": (round(cost, 8) if cost is not None else None) if llm else 0.0,
        "error_count": errors,
    }


def waited_s(events: list[dict], ended: float) -> float:
    """Seconds spent paused at Human nodes or lost worker gaps."""
    total = 0.0
    since = None
    last = None
    for ev in events:
        if since is not None and ev.get("ts"):
            total += max(0.0, ev["ts"] - since)
            since = None
        elif ev.get("type") == "run_recovered" and ev.get("ts") and last:
            total += max(0.0, ev["ts"] - last)
        if ev.get("type") == "run_waiting" and ev.get("ts"):
            since = ev["ts"]
        if ev.get("ts"):
            last = ev["ts"]
    return total + (max(0.0, ended - since) if since is not None else 0.0)


def create_instruments(m) -> dict:
    return {
        "runs": m.create_counter("studio.runs", unit="{run}", description="Finished runs"),
        "duration": m.create_histogram("studio.run.duration", unit="ms", description="Active run time"),
        "tokens": m.create_counter("studio.tokens", unit="{token}", description="LLM tokens"),
        "cost": m.create_counter("studio.cost", unit="USD", description="Estimated LLM cost"),
        "errors": m.create_counter("studio.errors", unit="{error}", description="Error events"),
        "llm_tokens": m.create_counter("studio.llm.tokens", unit="{token}", description="LLM tokens by model"),
        "llm_cost": m.create_counter("studio.llm.cost", unit="USD", description="Estimated LLM cost by model (priced calls only)"),
        "llm_unpriced": m.create_counter("studio.llm.unpriced", unit="{call}", description="LLM calls with no known price"),
        "llm_errors": m.create_counter("studio.llm.errors", unit="{error}", description="Failed LLM calls by code"),
        "llm_fallbacks": m.create_counter("studio.llm.fallbacks", unit="{call}", description="Calls answered by the fallback model"),
        "llm_duration": m.create_histogram("studio.llm.duration", unit="ms", description="Time of one model call (each fallback attempt on its own)"),
        "llm_ttft": m.create_histogram("studio.llm.ttft", unit="ms", description="Time to the first streamed token of one model call"),
        "embedding_tokens": m.create_counter("studio.embedding.tokens", unit="{token}", description="Input tokens sent to embedding models"),
        "embedding_cost": m.create_counter("studio.embedding.cost", unit="USD", description="Estimated embedding cost (priced models)"),
        "embedding_unpriced": m.create_counter("studio.embedding.unpriced", unit="{call}", description="Embedding calls to models with no price"),
        "channel_messages": m.create_counter("studio.channel.messages", unit="{message}", description="Channel messages sent and received (approvals, chat triggers)"),
        "mcp_calls": m.create_counter("studio.mcp.calls", unit="{call}", description="MCP tool calls"),
        "mcp_duration": m.create_histogram("studio.mcp.duration", unit="ms", description="Time of one MCP tool call"),
        "browser_sessions": m.create_counter("studio.browser.sessions", unit="{session}", description="Browser sessions opened and ended"),
        "browser_actions": m.create_counter("studio.browser.actions", unit="{action}", description="Browser actions by result"),
        "sandbox_executions": m.create_counter("studio.sandbox.executions", unit="{execution}", description="Code node executions"),
        "sandbox_duration": m.create_histogram("studio.sandbox.duration", unit="ms", description="Time of one Code node execution"),
        "chat_ratings": m.create_counter("studio.chat.ratings", unit="{rating}", description="Saved chat ratings by value"),
        "rate_limit_hits": m.create_counter("studio.rate_limit.hits", unit="{request}", description="Requests refused by a product limit"),
        "http_requests": m.create_counter("studio.http.server.requests", unit="{request}", description="HTTP requests"),
        "http_duration": m.create_histogram("studio.http.server.duration", unit="ms", description="HTTP request duration"),
        "ws": m.create_up_down_counter("studio.ws.connections", unit="{connection}", description="Open WebSocket connections"),
        "jobs_reaped": m.create_counter("studio.jobs.reaped", unit="{job}", description="Jobs requeued after their lease expired"),
        "jobs_recovered": m.create_counter("studio.jobs.recovered", unit="{job}", description="Unfinished runs requeued at start-up"),
    }


def register_gauges(m, probes, worker=None, product: Optional[Callable[[], Optional[dict]]] = None,
                    pool: Optional[Callable[[], dict]] = None) -> None:
    from opentelemetry.metrics import Observation
    snap = _Snapshot(probes.ready)

    def gauge(name: str, unit: str, desc: str, read: Callable[[], list]) -> None:
        def cb(_options):
            try:
                return [Observation(v, a) for v, a in read() if v is not None]
            except Exception:
                return []
        m.create_observable_gauge(name, callbacks=[cb], unit=unit, description=desc)

    def part(key: str) -> dict:
        return (snap.get() or {}).get(key) or {}

    def ok(key: str) -> list:
        v = part(key).get("ok")
        return [] if v is None else [(1 if v else 0, {})]

    gauge("studio.ready.db", "1", "Database probe (1 ok, 0 failing)", lambda: ok("database"))
    gauge("studio.ready.db.latency", "ms", "Database probe latency", lambda: [(part("database").get("latency_ms"), {})])
    gauge("studio.ready.redis", "1", "Redis probe when REDIS_URL is set (1 ok, 0 failing)", lambda: ok("redis"))
    gauge("studio.ready.redis.latency", "ms", "Redis probe latency", lambda: [(part("redis").get("latency_ms"), {})])
    gauge("studio.queue.depth", "{job}", "Jobs by state", lambda: [(part("queue").get(s), labels(state=s)) for s in ("ready", "delayed", "processing")])
    gauge("studio.queue.oldest_age", "s", "Age of the oldest queued run", lambda: [(part("queue").get("oldest_queued_age_s"), {})])
    gauge("studio.worker.heartbeat_age", "s", "Age of the newest worker heartbeat", lambda: [(part("worker").get("heartbeat_age_s"), {})])
    gauge("studio.run_bus.in_memory", "1", "1 when the run bus is in-memory (no REDIS_URL)", lambda: [(1 if (snap.get() or {}).get("run_bus") == "memory" else 0, {})])
    if worker is not None:
        gauge("studio.worker.busy", "{slot}", "Busy job slots of this worker", lambda: [(worker.busy, {})])
        gauge("studio.worker.capacity", "{slot}", "Job slots of this worker", lambda: [(worker.capacity, {})])
    gauge("studio.process.rss", "By", "Resident memory of this process", lambda: [(process_rss_bytes(), {})])
    if pool is not None:
        gauge("studio.db.pool.in_use", "{connection}", "Database connections checked out of this process's pool", lambda: [(pool().get("in_use"), {})])
        gauge("studio.db.pool.idle", "{connection}", "Idle database connections in this process's pool", lambda: [(pool().get("idle"), {})])
        gauge("studio.db.pool.overflow", "{connection}", "Connections beyond the pool size in this process", lambda: [(pool().get("overflow"), {})])
    m.create_observable_counter("studio.process.cpu_time", unit="s", description="CPU time of this process",
                                callbacks=[lambda _o: [Observation(process_cpu_seconds())]])
    if worker is None or product is None:
        return
    health = _Snapshot(product, PRODUCT_TTL)

    def count(group: str, key: str) -> list:
        return [(((health.get() or {}).get(group) or {}).get(key), {})]

    gauge("studio.approvals.waiting", "{approval}", "Human steps waiting for an answer", lambda: count("approvals", "waiting"))
    gauge("studio.approvals.oldest_age", "s", "Age of the oldest waiting human step", lambda: count("approvals", "oldest_age_s"))
    gauge("studio.webhooks.failed", "{delivery}", "Webhook deliveries that failed in the last hour", lambda: count("webhooks", "failed"))
    gauge("studio.webhooks.retrying", "{delivery}", "Webhook deliveries waiting for a retry", lambda: count("webhooks", "retrying"))
    gauge("studio.schedules.overdue", "{schedule}", "Enabled schedules more than 5 minutes late", lambda: count("schedules", "overdue"))
    gauge("studio.schedules.disabled", "{schedule}", "Schedules the scheduler turned off", lambda: count("schedules", "disabled"))
    gauge("studio.browser.active", "{session}", "Browser sessions open now (all processes)", lambda: count("browsers", "active"))

    def refused() -> list:
        rows = ((health.get() or {}).get("channels") or {}).get("refused") or []
        return [(r.get("count"), labels(code=r.get("code"), kind=r.get("kind"))) for r in rows]

    gauge("studio.chat.refused", "{message}", "Chat trigger messages refused in the last hour, by code and platform", refused)
