"""Generated helpers for export slots' neighbours.

The strings are source text inserted into the Python and TypeScript files. They import nothing from Superstep.
A missing prefix still raises the managed-connection placeholder. Settings and secrets are read from the environment.
"""
from .export_runtime_approval import PY_APPROVAL, TS_APPROVAL
from .export_runtime_managed_py import PY_MANAGED
from .export_runtime_managed_ts import TS_MANAGED

__all__ = ["PY_APPROVAL", "PY_MANAGED", "TS_APPROVAL", "TS_MANAGED"]
