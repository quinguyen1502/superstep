"""Run telemetry: per-run summary metrics + OpenTelemetry traces.

- `summarize(events, ...)` -> metrics persisted on each run.
- `Telemetry` turns a run's events into live OTel spans (`start_run`, `node`, `end_run`) and metrics.
- With no exporters/readers configured (or OTEL_SDK_DISABLED=true), tracing/metrics stay a no-op without importing opentelemetry.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import uuid
from typing import Any, Callable, Optional

from .telemetry_metrics import (
    ENUMS, LABELS, LLM_CODES, PROBE_ROUTES, PRODUCT_TTL, SNAPSHOT_TTL,
    _Snapshot, create_instruments, is_llm_code, labels, process_cpu_seconds, process_rss_bytes,
    register_gauges, summarize, waited_s,
)

__all__ = [
    "ENUMS", "LABELS", "LLM_CODES", "PROBE_ROUTES", "PRODUCT_TTL", "SNAPSHOT_TTL",
    "RunScope", "RunSpan", "Telemetry", "_Snapshot", "_scoped",
    "current_request", "disable_langchain_tracer", "exporter_configs",
    "is_llm_code", "labels", "process_cpu_seconds", "process_rss_bytes",
    "redis_key_prefix", "summarize", "trace_url", "waited_s",
]

TRUE = ("1", "true", "yes", "on")
LANGSMITH_DEFAULT = "https://api.smith.langchain.com"
SCOPE = "superstep"  # instrumentation scope of run and node spans: the only spans LangSmith receives
HTTP_SCOPE = "superstep.http"
REDIS_KEY_PART = re.compile(r"^[a-z_]{1,24}$")


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def exporter_configs() -> list[dict]:
    """Which span exporters the environment asks for (pure; no SDK import)."""
    if _env("OTEL_SDK_DISABLED").lower() in TRUE:
        return []
    out = []
    if (_env("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT") or _env("OTEL_EXPORTER_OTLP_ENDPOINT")) and _env("OTEL_TRACES_EXPORTER").lower() != "none":
        out.append({"name": "otlp"})
    if _env("LANGSMITH_API_KEY") and _env("LANGSMITH_TRACING").lower() in TRUE:
        base = (_env("LANGSMITH_ENDPOINT") or LANGSMITH_DEFAULT).rstrip("/")
        headers = {"x-api-key": _env("LANGSMITH_API_KEY")}
        if _env("LANGSMITH_PROJECT"):
            headers["Langsmith-Project"] = _env("LANGSMITH_PROJECT")
        out.append({"name": "langsmith", "endpoint": f"{base}/otel/v1/traces", "headers": headers})
    return out


def disable_langchain_tracer() -> None:
    """Disable LangChain's own LangSmith tracer inside nodes so LLM calls are not double-exported."""
    os.environ["LANGSMITH_TRACING_V2"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    try:
        import langsmith
        from langsmith import utils as ls_utils
        ls_utils.get_env_var.cache_clear()
        langsmith.configure(enabled=False)
    except Exception:
        pass


def trace_url(trace_id: Optional[str], root: Optional[str] = None) -> Optional[str]:
    """Link to STUDIO_TRACE_URL if set, else the run in LangSmith when tracing goes there."""
    tpl = _env("STUDIO_TRACE_URL")
    if tpl:
        return tpl.replace("{trace_id}", trace_id) if trace_id else None
    from .langsmith import run_url
    return run_url(root) if trace_id else None


def _ns(seconds: float) -> int:
    return int(seconds * 1e9)


def redis_key_prefix(args) -> str:
    """Leading fixed words of a Redis key, omitting dynamic IDs or names."""
    key = args[1] if len(args) > 1 and isinstance(args[1], (str, bytes)) else ""
    if isinstance(key, bytes):
        key = key.decode("utf-8", "replace")
    out = []
    for part in key.split(":")[:3]:
        if not REDIS_KEY_PART.match(part):
            break
        out.append(part)
    return ":".join(out)


def _redis_hook(span, _instance, args, _kwargs) -> None:
    if span is not None and span.is_recording() and (prefix := redis_key_prefix(args)):
        span.set_attribute("studio.redis.key_prefix", prefix)


def current_request() -> Optional[dict]:
    """{trace_id, span_id} of the request span in context (STUDIO_OTEL_INSTRUMENT)."""
    if "opentelemetry.trace" not in sys.modules:
        return None
    from opentelemetry import trace
    span = trace.get_current_span()
    c = span.get_span_context()
    if not (c.is_valid and span.is_recording()):
        return None
    return {"trace_id": format(c.trace_id, "032x"), "span_id": format(c.span_id, "016x")}


def _scoped(exporter, scopes=(SCOPE,)):
    """Wraps a span exporter so it only sees spans of `scopes`."""
    from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

    class Scoped(SpanExporter):
        def __init__(self, inner):
            self.inner = inner

        def export(self, spans):
            keep = [s for s in spans if s.instrumentation_scope is not None and s.instrumentation_scope.name in scopes]
            return self.inner.export(keep) if keep else SpanExportResult.SUCCESS

        def shutdown(self):
            return self.inner.shutdown()

        def force_flush(self, timeout_millis: int = 30000):
            return self.inner.force_flush(timeout_millis)

    return Scoped(exporter)


def _sampler():
    """Parent-based, always on, except client spans outside a request or run are dropped."""
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON, Decision, ParentBased, Sampler, SamplingResult
    from opentelemetry.trace import SpanKind

    class NoOrphanClients(Sampler):
        def should_sample(self, parent_context, trace_id, name, kind=None, attributes=None, links=None, trace_state=None):
            if kind == SpanKind.CLIENT:
                return SamplingResult(Decision.DROP)
            return ALWAYS_ON.should_sample(parent_context, trace_id, name, kind, attributes, links, trace_state)

        def get_description(self) -> str:
            return "NoOrphanClients"

    return ParentBased(root=NoOrphanClients())


class RunScope:
    """Attach/detach a run segment root span on the current OTel context."""

    def __init__(self, telemetry: "Telemetry"):
        self.telemetry, self.token = telemetry, None

    def enter(self, rs: Optional["RunSpan"]) -> None:
        if rs is None or self.token is not None or not self.telemetry.instrumented:
            return
        from opentelemetry import context
        self.token = context.attach(rs.ctx)

    def close(self) -> None:
        if self.token is None:
            return
        from opentelemetry import context
        try:
            context.detach(self.token)
        finally:
            self.token = None


class RunSpan:
    """Live root span of one run segment: node spans are exported as each node finishes."""

    def __init__(self, span, ctx, run: dict, name: str = "run", parent: Optional[dict] = None):
        self.span, self.ctx, self.run, self.name, self.parent = span, ctx, run, name, parent

    @property
    def ids(self) -> dict:
        c = self.span.get_span_context()
        return {"trace_id": format(c.trace_id, "032x"), "span_id": format(c.span_id, "016x")}

    @property
    def ref(self) -> dict:
        p = {k: self.parent[k] for k in ("trace_id", "span_id")} if self.parent and self.parent.get("span_id") else None
        return {**self.ids, "name": self.name, "started": self.run["started"], "parent": p}


class _IdGenerator:
    """Random IDs unless forced per-thread when closing a lost worker segment."""

    def __init__(self):
        from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
        self._rand = RandomIdGenerator()
        self._forced = threading.local()

    def force(self, trace_id: Optional[int], span_id: Optional[int]) -> None:
        self._forced.ids = (trace_id, span_id)

    def generate_trace_id(self) -> int:
        f = getattr(self._forced, "ids", None)
        return f[0] if f and f[0] else self._rand.generate_trace_id()

    def is_trace_id_random(self) -> bool:
        return True

    def generate_span_id(self) -> int:
        f = getattr(self._forced, "ids", None)
        if f and f[1]:
            self._forced.ids = None
            return f[1]
        return self._rand.generate_span_id()


class Telemetry:
    """Process-level telemetry facade (spans and metrics; no-op when unconfigured)."""

    def __init__(self, exporters: Optional[list] = None, sync: bool = False, metric_readers: Optional[list] = None,
                 instrument: Optional[bool] = None):
        self._tracer = None
        self._provider = None
        self._meter_provider = None
        self._m: dict = {}
        if instrument is None:
            from ..core import config
            instrument = config.otel_instrument()
        if exporters is None:
            exporters = self._from_env()
        self.instrumented = bool(exporters) and bool(instrument)
        if metric_readers is None:
            metric_readers = self._metric_readers_from_env()
        if exporters or metric_readers:
            from opentelemetry.sdk.resources import Resource
            res = Resource.create({"service.name": _env("OTEL_SERVICE_NAME") or "superstep",
                                   "service.instance.id": uuid.uuid4().hex[:12]})
        if exporters:
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
            self._ids = _IdGenerator()
            extra = {"sampler": _sampler()} if self.instrumented else {}
            self._provider = TracerProvider(resource=res, id_generator=self._ids, **extra)
            for ex in exporters:
                self._provider.add_span_processor(SimpleSpanProcessor(ex) if sync else BatchSpanProcessor(ex))
            self._tracer = self._provider.get_tracer(SCOPE)
            self._http_tracer = self._provider.get_tracer(HTTP_SCOPE)
            self.exporters = [type(e).__name__ for e in exporters]
        if metric_readers:
            from opentelemetry.sdk.metrics import MeterProvider
            self._meter_provider = MeterProvider(resource=res, metric_readers=metric_readers)
            m = self._meter_provider.get_meter("superstep")
            self._m = create_instruments(m)
            self._meter = m
        self._watching = False

    @staticmethod
    def _from_env() -> list:
        cfgs = exporter_configs()
        if not cfgs:
            return []
        if any(c["name"] == "langsmith" for c in cfgs):
            disable_langchain_tracer()
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        return [OTLPSpanExporter() if c["name"] == "otlp" else _scoped(OTLPSpanExporter(endpoint=c["endpoint"], headers=c["headers"]))
                for c in cfgs]

    @staticmethod
    def _metric_readers_from_env() -> list:
        from ..core import config
        if not config.otel_metrics() or _env("OTEL_SDK_DISABLED").lower() in TRUE:
            return []
        if not (_env("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT") or _env("OTEL_EXPORTER_OTLP_ENDPOINT")):
            return []
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        return [PeriodicExportingMetricReader(OTLPMetricExporter())]

    @property
    def enabled(self) -> bool:
        return self._tracer is not None

    @property
    def metrics_enabled(self) -> bool:
        return bool(self._m)

    def flush(self) -> None:
        if self._provider:
            self._provider.force_flush()
        if self._meter_provider:
            self._meter_provider.force_flush()

    @staticmethod
    def _sc(ref: Optional[dict]):
        if not (ref and ref.get("trace_id") and ref.get("span_id")):
            return None
        from opentelemetry.trace import SpanContext, TraceFlags
        return SpanContext(int(ref["trace_id"], 16), int(ref["span_id"], 16), is_remote=True, trace_flags=TraceFlags(TraceFlags.SAMPLED))

    def _ctx(self, ref: Optional[dict]):
        from opentelemetry import trace
        from opentelemetry.trace import NonRecordingSpan
        sc = self._sc(ref)
        return trace.set_span_in_context(NonRecordingSpan(sc)) if sc else None

    def start_run(self, run: dict, parent: Optional[dict] = None, links: Optional[list] = None,
                  request: Optional[dict] = None) -> Optional[RunSpan]:
        if not self.enabled:
            return None
        from opentelemetry import trace
        from opentelemetry.context import Context
        from opentelemetry.trace import Link
        pctx = self._ctx(parent)
        name = "run" if pctx is None else f"run ({run.get('segment') or 'resumed'})"
        lk = [Link(sc, {"studio.link": "previous_segment"}) for sc in (self._sc(r) for r in links or []) if sc]
        if self.instrumented and (req := request or current_request()) and (sc := self._sc(req)):
            lk.append(Link(sc, {"studio.link": "request"}))
        root = self._tracer.start_span(name, context=pctx if pctx is not None else Context(), start_time=_ns(run["started"]), links=lk, attributes={
            "studio.run.id": run["id"], "studio.workflow.id": run.get("workflow_id") or "adhoc", "studio.user.id": run.get("owner") or ""})
        return RunSpan(root, trace.set_span_in_context(root), run, name, parent if pctx else None)

    def close_lost(self, ref: dict, ended: float) -> None:
        if not self.enabled or not (ref and ref.get("span_id") and ref.get("started")):
            return
        from opentelemetry.trace import Status, StatusCode
        self._ids.force(int(ref["trace_id"], 16), int(ref["span_id"], 16))
        try:
            span = self._tracer.start_span(ref.get("name") or "run", context=self._ctx(ref.get("parent")), start_time=_ns(ref["started"]),
                                           attributes={"studio.run.lost": True, "studio.run.status": "lost"})
        finally:
            self._ids.force(None, None)
        span.set_status(Status(StatusCode.ERROR, "worker lost the run; continued in a recovered segment"))
        span.end(end_time=_ns(max(ended, ref["started"])))

    def node(self, rs: Optional[RunSpan], ev: dict) -> None:
        if rs is None or ev.get("type") not in ("node_finished", "error") or not ev.get("node"):
            return
        from opentelemetry.trace import Status, StatusCode
        end = ev.get("ts") or rs.run.get("ended") or rs.run["started"]
        start = end - (ev.get("duration_ms") or 0) / 1000
        attrs: dict[str, Any] = {
            "studio.node.id": ev["node"], "studio.node.type": ev.get("node_type") or "",
            "studio.node.label": ev.get("label") or "", "studio.node.iteration": ev.get("iteration") or 1,
            "studio.node.duration_ms": ev.get("duration_ms") or 0,
        }
        if (u := ev.get("usage")):
            attrs.update({"gen_ai.system": u["provider"], "gen_ai.request.model": u["model"],
                          "gen_ai.usage.input_tokens": u["tokens_in"], "gen_ai.usage.output_tokens": u["tokens_out"],
                          "studio.usage.estimated": u["estimated"]})
            if u["cost_usd"] is not None:
                attrs["studio.cost_usd"] = u["cost_usd"]
        span = self._tracer.start_span(f"node {ev.get('label') or ev['node']}", context=rs.ctx, start_time=_ns(start), attributes=attrs)
        if ev["type"] == "error":
            err = ev.get("error") or {}
            span.set_status(Status(StatusCode.ERROR, err.get("message") or ""))
            span.add_event("exception", {"exception.type": err.get("code") or "NODE_FAILED", "exception.message": err.get("message") or ""})
        else:
            span.set_status(Status(StatusCode.OK))
        span.end(end_time=_ns(end))

    def end_run(self, rs: Optional[RunSpan], run: dict, metrics: dict, observe: bool = True) -> Optional[str]:
        if observe:
            self.observe(run, metrics)
        if rs is None:
            return None
        from opentelemetry.trace import Status, StatusCode
        root = rs.span
        for k, v in {"studio.run.status": run["status"], "studio.run.error_count": metrics["error_count"],
                     "gen_ai.usage.input_tokens": metrics["tokens_in"], "gen_ai.usage.output_tokens": metrics["tokens_out"]}.items():
            root.set_attribute(k, v)
        if metrics.get("cost_usd") is not None:
            root.set_attribute("studio.cost_usd", metrics["cost_usd"])
        if run["status"] == "ok":
            root.set_status(Status(StatusCode.OK))
        elif run["status"] in ("error", "timeout"):
            root.set_status(Status(StatusCode.ERROR, run["status"]))
        root.end(end_time=_ns(run["ended"]))
        return rs.ids["trace_id"]

    def record_run(self, run: dict, events: list[dict], metrics: dict, parent: Optional[dict] = None) -> Optional[str]:
        rs = self.start_run(run, parent)
        for ev in events:
            self.node(rs, ev)
        return self.end_run(rs, run, metrics)

    def observe(self, run: dict, metrics: dict) -> None:
        if not self._m or run["status"] == "waiting":
            return
        a = labels(status=run["status"], source=run.get("source") or "ui", workflow_id=run.get("workflow_id") or "adhoc")
        self._m["runs"].add(1, a)
        self._m["duration"].record(metrics["duration_ms"], a)
        self._m["tokens"].add(metrics["tokens_in"], {**a, "direction": "input"})
        self._m["tokens"].add(metrics["tokens_out"], {**a, "direction": "output"})
        if metrics.get("cost_usd"):
            self._m["cost"].add(metrics["cost_usd"], a)
        if metrics["error_count"]:
            self._m["errors"].add(metrics["error_count"], a)

    def scope(self) -> RunScope:
        return RunScope(self)

    def instrument(self, engine=None) -> bool:
        if not self.instrumented:
            return False
        from opentelemetry.instrumentation.redis import RedisInstrumentor
        from opentelemetry.instrumentation.sqlalchemy.engine import EngineTracer
        from opentelemetry.metrics import NoOpUpDownCounter
        if engine is not None and not getattr(engine, "_studio_traced", False):
            EngineTracer(self._provider.get_tracer("opentelemetry.instrumentation.sqlalchemy"), engine,
                         NoOpUpDownCounter("db.client.connections.usage"), enable_commenter=False)
            engine._studio_traced = True
        if not RedisInstrumentor().is_instrumented_by_opentelemetry:
            RedisInstrumentor().instrument(tracer_provider=self._provider, request_hook=_redis_hook)
        return True

    @staticmethod
    def uninstrument() -> None:
        if "opentelemetry.instrumentation.sqlalchemy.engine" in sys.modules:
            from opentelemetry.instrumentation.sqlalchemy.engine import EngineTracer
            EngineTracer.remove_all_event_listeners()
        if "opentelemetry.instrumentation.redis" in sys.modules:
            from opentelemetry.instrumentation.redis import RedisInstrumentor
            RedisInstrumentor().uninstrument()

    def open_http(self, scope) -> Optional[tuple]:
        if not self.instrumented or scope["type"] not in ("http", "websocket") or scope.get("path") in PROBE_ROUTES:
            return None
        from opentelemetry import context, trace
        from opentelemetry.trace import SpanKind
        from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers") or [] if k in (b"traceparent", b"tracestate")}
        method = scope.get("method") or "GET" if scope["type"] == "http" else "WS"
        span = self._http_tracer.start_span(method, context=TraceContextTextMapPropagator().extract(headers), kind=SpanKind.SERVER,
                                            attributes={"http.request.method": method, "url.scheme": scope.get("scheme") or "http"})
        return span, method, context.attach(trace.set_span_in_context(span))

    @staticmethod
    def close_http(handle: tuple, route: str, status: Optional[int]) -> None:
        from opentelemetry import context
        from opentelemetry.trace import Status, StatusCode
        span, method, token = handle
        try:
            span.update_name(f"{method} {route}")
            span.set_attribute("http.route", route)
            if status is not None:
                span.set_attribute("http.response.status_code", status)
                if status >= 500:
                    span.set_status(Status(StatusCode.ERROR))
            span.end()
        finally:
            context.detach(token)

    def model_event(self, ev: dict, workflow_id: Optional[str]) -> None:
        if not self._m:
            return
        wf = workflow_id or "adhoc"
        u = ev.get("usage")
        if ev.get("type") in ("node_finished", "approval_review") and u and u.get("provider") != "workflow":
            a = labels(model=u.get("model"), provider=u.get("provider"), workflow_id=wf)
            self._m["llm_tokens"].add(int(u.get("tokens_in") or 0), {**a, "direction": "input"})
            self._m["llm_tokens"].add(int(u.get("tokens_out") or 0), {**a, "direction": "output"})
            if u.get("cost_usd") is None:
                self._m["llm_unpriced"].add(1, labels(model=u.get("model"), provider=u.get("provider")))
            elif u["cost_usd"]:
                self._m["llm_cost"].add(u["cost_usd"], a)
        attempts = [x for x in ev.get("model_attempts") or [] if isinstance(x, dict)]
        failed = [x for x in attempts if x.get("status") == "error"]
        for x in failed:
            self._m["llm_errors"].add(1, labels(code=x.get("code"), provider=x.get("provider"), model=x.get("model")))
        answered = next((x for x in attempts if x.get("status") == "ok" and x.get("attempt") == 2), None)
        if answered and failed:
            self._m["llm_fallbacks"].add(1, labels(primary_provider=failed[0].get("provider"), fallback_provider=answered.get("provider"),
                                                   code=failed[0].get("code")))
        if ev.get("type") == "error" and not attempts and is_llm_code(ev.get("code")):
            self._m["llm_errors"].add(1, labels(code=ev["code"], provider=ev.get("provider") or "unknown", model=ev.get("model") or "unknown"))

    def embedding_call(self, u: dict) -> None:
        if not self._m:
            return
        a = labels(model=u.get("model"), provider=u.get("provider"), source=u.get("source") or "ingest")
        self._m["embedding_tokens"].add(int(u.get("tokens_in") or 0), a)
        if u.get("cost_usd") is None:
            self._m["embedding_unpriced"].add(1, a)
        elif u["cost_usd"]:
            self._m["embedding_cost"].add(u["cost_usd"], a)

    def activity_event(self, event: str, f: dict) -> None:
        if not self._m:
            return
        m = self._m
        if event == "channel":
            m["channel_messages"].add(1, labels(kind=f.get("kind"), direction=f.get("direction"), status=f.get("status")))
        elif event == "mcp":
            a = labels(transport=f.get("transport"), status=f.get("status"), code=f.get("code"))
            m["mcp_calls"].add(1, a)
            m["mcp_duration"].record(f.get("duration_ms") or 0.0, a)
        elif event == "browser_session":
            m["browser_sessions"].add(1, labels(status=f.get("status")))
        elif event == "browser_action":
            m["browser_actions"].add(1, labels(status=f.get("status"), code=f.get("code")))
        elif event == "sandbox":
            a = labels(runtime=f.get("runtime"), language=f.get("language"), status=f.get("status"))
            m["sandbox_executions"].add(1, a)
            m["sandbox_duration"].record(f.get("duration_ms") or 0.0, a)
        elif event == "chat_rating":
            m["chat_ratings"].add(1, labels(rating=f.get("rating"), workflow_id=f.get("workflow_id")))
        elif event == "rate_limit":
            m["rate_limit_hits"].add(1, labels(scope=f.get("scope")))

    def model_call(self, rec: dict) -> None:
        if not self._m or rec.get("kind") != "llm":
            return
        a = labels(model=rec.get("model"), provider=rec.get("provider"), status=rec.get("status") or "ok")
        if rec.get("duration_ms") is not None:
            self._m["llm_duration"].record(rec["duration_ms"], a)
        if rec.get("ttft_ms") is not None:
            self._m["llm_ttft"].record(rec["ttft_ms"], a)

    def http_request(self, route: str, method: str, status: int, ms: float) -> None:
        if not self._m:
            return
        a = labels(route=route, method=method, status_class=f"{status // 100}xx")
        self._m["http_requests"].add(1, a)
        if route not in PROBE_ROUTES:
            self._m["http_duration"].record(ms, a)

    def websocket(self, delta: int) -> None:
        if self._m:
            self._m["ws"].add(delta)

    def jobs(self, kind: str, n: int) -> None:
        if self._m and n:
            self._m[f"jobs_{kind}"].add(n)

    def watch(self, probes, worker=None, product: Optional[Callable[[], Optional[dict]]] = None,
              pool: Optional[Callable[[], dict]] = None) -> None:
        if not self._m or self._watching:
            return
        self._watching = True
        register_gauges(self._meter, probes, worker=worker, product=product, pool=pool)
