"""Standalone TypeScript browser runtime embedded in LangGraph.js exports.

Generated files import nothing from Superstep. The string is inserted after
``const BROWSER_POLICY``. ``__LANGGRAPH_SPEC__`` is replaced with the quoted
LangGraph.js specifier at emit time.
"""
from .browser_export_ts_core import TS_RUNTIME_CORE
from .browser_export_ts_live import TS_RUNTIME_LIVE

TS_RUNTIME = TS_RUNTIME_CORE + TS_RUNTIME_LIVE
