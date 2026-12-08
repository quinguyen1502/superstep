"""Standalone Python Dataset runtime embedded in the exported graph."""
from inspect import getsource

from ..core import dataset_filters, dataset_formula, dataset_rules, dataset_types
from ..schemas import dataset
from .dataset_nodes import INPUTS
from .dataset_python_standalone_ops import STANDALONE_OPS
from .dataset_python_standalone_storage import STANDALONE_STORAGE

def python_standalone() -> str:
    # Keep the generated value and request contract identical to the connected API.
    operation_inputs = {operation: sorted(args) for operation, args in INPUTS.items()}
    shared = [
        getsource(dataset_types).split("from .errors import AppError\n", 1)[1],
        getsource(dataset_filters).split("from .dataset_types import COLUMN_KEY_PATTERN, FILTER_OPERATORS\n", 1)[1],
        getsource(dataset_rules).split("from .errors import AppError\n", 1)[1],
        getsource(dataset_formula).split("CellValue, DatasetValue\n", 1)[1],
        "ColumnKey = Annotated[str, Field(pattern=COLUMN_KEY_PATTERN)]",
        f"DATASET_OPERATION_INPUTS = {operation_inputs!r}",
        "RowValues = Annotated[dict[ColumnKey, DatasetValue], Field(max_length=100)]",
        *(getsource(cls) for cls in (dataset.DatasetFilter, dataset.DatasetSort, dataset.DatasetRowQuery,
                                     dataset.DatasetQueryFilter, dataset.DatasetFilterRule, dataset.DatasetFilterGroup,
                                     dataset.DatasetFilterQuery, dataset.DatasetGroupedRowQuery, dataset.DatasetSummaryQuery,
                                     dataset.DatasetAggregateQuery, dataset.DatasetRowIn, dataset.DatasetRowUpsert)),
    ]
    return "\n".join((IMPORTS, *shared, STANDALONE))


IMPORTS = r'''
# --- Standalone Dataset storage --------------------------------------------------------------------------------
import json
import math
import operator
import re
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import time as dataset_now
from typing import Annotated, Literal, TypeAlias, get_args
from urllib.parse import urlsplit

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy.dialects.postgresql import JSONB, insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert


class AppError(RuntimeError):
    def __init__(self, code: str, **details):
        self.code = code
        super().__init__(f"{code}: " + ", ".join(f"{key}={value}" for key, value in details.items()) if details else code)
'''


STANDALONE = STANDALONE_STORAGE + STANDALONE_OPS
