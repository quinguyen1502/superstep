"""Standalone TypeScript Dataset runtime embedded in the exported graph."""
import json

from ..core.dataset_types import SNAPSHOT_MAX_ROWS
from .dataset_nodes import INPUTS
from .dataset_typescript_standalone_core import STANDALONE_CORE
from .dataset_typescript_standalone_ops import STANDALONE_OPS
from .dataset_typescript_standalone_storage import STANDALONE_STORAGE

def typescript_standalone() -> str:
    # The operation names stay aligned with the connected API and the Python standalone runtime.
    inputs = {operation: sorted(names) for operation, names in INPUTS.items()}
    return (STANDALONE.replace("__OPERATION_INPUTS__", json.dumps(inputs, separators=(",", ":")))
            .replace("__SNAPSHOT_MAX_ROWS__", str(SNAPSHOT_MAX_ROWS)))


STANDALONE = STANDALONE_CORE + STANDALONE_STORAGE + STANDALONE_OPS
