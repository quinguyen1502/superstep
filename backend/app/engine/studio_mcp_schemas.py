"""Pure tool specifications and capability catalog for the Studio Authoring MCP server."""
from __future__ import annotations

from typing import get_args

from ..core.dataset_types import COLUMN_KEY_PATTERN, ColumnKind, FILTER_OPERATORS, SummaryFunction
from . import checks as C, storage_files
from .tools import PARAMETERS as BUILTIN_TOOL_PARAMETERS
from .validator import TYPES as NODE_TYPES

READ_SCOPE = "studio:read"
WRITE_SCOPE = "studio:write"


def capabilities_payload() -> dict:
    """Authoring metadata derived from live engine constants."""
    return {
        "node_types": list(NODE_TYPES),
        "dataset": {
            "column_kinds": list(get_args(ColumnKind)) + ["relation"],
            "column_key_pattern": COLUMN_KEY_PATTERN,
            "filter_operators": list(FILTER_OPERATORS),
            "summary_functions": list(get_args(SummaryFunction)),
            "node_operations": ["find_rows", "aggregate_rows", "get_row", "insert_row", "upsert_row"],
            "grant_permissions": ["read", "write", "read_write"],
        },
        "storage": {
            "node_operations": list(storage_files.NODE_OPERATIONS),
            "agent_operations": list(storage_files.AGENT_OPERATIONS),
            "grant_permissions": ["read", "write", "read_write"],
            "supported_text_extensions": sorted(storage_files.ALLOWED_EXTS),
        },
        "test_checks": {
            "kinds": list(C.KINDS),
            "status_values": list(C.STATUSES),
            "field_operators": list(C.OPS),
        },
        "builtin_functions": {name: schema for name, schema in BUILTIN_TOOL_PARAMETERS.items()},
        "conventions": {
            "templating": "{{state.field}} renders workflow state fields into node prompts, URLs, queries, and arguments.",
            "condition_paths": "Condition nodes accept either a top-level field or a dot-path (`field.key`, `items.0.status`) in `data.field`.",
            "chat_context": "When a workflow declares a `chat` state field of type `object`, Studio Chat and `signed_in` Public Chat inject `{user: {id, name, email, kind: 'studio'}, meta: {}}`, and `app` JWT sessions inject `{user: {id, name, kind: 'app'}, meta}`.",
            "workflow_shape": {
                "required_keys": ["name", "nodes", "edges", "state"],
                "start_and_end": "Every workflow needs exactly one start node and at least one end node.",
                "state_entry": {"name": "snake_case_key", "type": "string|number|boolean|object|array", "reducer": "replace|append"},
            },
            "safety": "Studio Authoring MCP is non-destructive: delete/revoke tools are omitted and workflow dataset grants always set allow_delete=false.",
        },
    }


def _col_schema() -> dict:
    return {
        "type": "object",
        "required": ["key", "kind", "label"],
        "properties": {
            "key": {"type": "string", "description": "Unique column key matching ^[a-z][a-z0-9_]{0,62}$"},
            "label": {"type": "string"},
            "kind": {"type": "string"},
            "required": {"type": "boolean", "default": False},
            "unique": {"type": "boolean", "default": False},
            "default": {},
            "options": {"type": "array", "items": {"type": "string"}},
            "formula": {"type": "object"},
            "relation": {"type": "object"},
            "validation_rules": {"type": "object"},
            "display_format": {"type": "object"},
        },
    }


TOOLS: list[dict] = [
    {
        "name": "studio_get_capabilities",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Return supported workflow node types, dataset column kinds and operators, test check formats, and built-in function tools.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "studio_list_resources",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "List non-secret references for configured credentials, knowledge bases, MCP servers, storage collections, approval channels, and datasets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["all", "credentials", "knowledge_bases", "mcp_servers", "storage_collections", "channels", "datasets"],
                    "default": "all",
                },
            },
        },
    },
    {
        "name": "studio_list_templates",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "List starter and organization workflow templates available in the studio library.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "studio_get_template",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Fetch full workflow graph and metadata for a template by id.",
        "input_schema": {
            "type": "object",
            "required": ["template_id"],
            "properties": {"template_id": {"type": "string"}},
        },
    },
    {
        "name": "studio_list_workflows",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "List workflows visible to the authenticated user with id, name, version, node_count, and last run status.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "studio_get_workflow",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Fetch complete workflow graph, state schema, version, and access metadata by workflow id.",
        "input_schema": {
            "type": "object",
            "required": ["workflow_id"],
            "properties": {"workflow_id": {"type": "string"}},
        },
    },
    {
        "name": "studio_validate_workflow",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Statically validate a workflow graph (nodes, edges, state references, subgraph/dataset contracts) without saving it.",
        "input_schema": {
            "type": "object",
            "required": ["workflow"],
            "properties": {"workflow": {"type": "object"}},
        },
    },
    {
        "name": "studio_list_datasets",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "List structured datasets visible to the authenticated user.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
        },
    },
    {
        "name": "studio_get_dataset",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Fetch dataset columns, schema revision, and workflow grant metadata by dataset id.",
        "input_schema": {
            "type": "object",
            "required": ["dataset_id"],
            "properties": {"dataset_id": {"type": "string"}},
        },
    },
    {
        "name": "studio_query_dataset_rows",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Query rows in a dataset with optional search, filters, sorting, and pagination.",
        "input_schema": {
            "type": "object",
            "required": ["dataset_id"],
            "properties": {
                "dataset_id": {"type": "string"},
                "search": {"type": "string"},
                "filters": {"type": "array", "items": {"type": "object"}},
                "filter_mode": {"type": "string", "enum": ["and", "or"], "default": "and"},
                "sorts": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
        },
    },
    {
        "name": "studio_export_workflow",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Export a saved workflow into runnable Python or TypeScript LangGraph source code.",
        "input_schema": {
            "type": "object",
            "required": ["workflow_id"],
            "properties": {
                "workflow_id": {"type": "string"},
                "language": {"type": "string", "enum": ["python", "typescript"], "default": "python"},
                "version": {"type": "integer", "minimum": 1},
            },
        },
    },
    {
        "name": "studio_apply_template",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Create a new workflow (plus any starter helper workflows and test cases) from a library template.",
        "input_schema": {
            "type": "object",
            "required": ["template_id"],
            "properties": {
                "template_id": {"type": "string"},
                "name": {"type": "string"},
            },
        },
    },
    {
        "name": "studio_save_workflow",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Create a new workflow (omit workflow.id) or update an existing workflow in place, returning validation results.",
        "input_schema": {
            "type": "object",
            "required": ["workflow"],
            "properties": {"workflow": {"type": "object"}},
        },
    },
    {
        "name": "studio_create_dataset",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Create a structured dataset with typed columns for workflows and agents.",
        "input_schema": {
            "type": "object",
            "required": ["name", "columns"],
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "team_id": {"type": "string"},
                "columns": {"type": "array", "minItems": 1, "items": _col_schema()},
            },
        },
    },
    {
        "name": "studio_add_dataset_column",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Append a column to an existing dataset using optimistic concurrency on schema revision.",
        "input_schema": {
            "type": "object",
            "required": ["dataset_id", "revision", "column"],
            "properties": {
                "dataset_id": {"type": "string"},
                "revision": {"type": "integer", "minimum": 1},
                "column": _col_schema(),
            },
        },
    },
    {
        "name": "studio_upsert_dataset_rows",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Insert or upsert up to 50 rows into a dataset (non-destructive; never deletes rows).",
        "input_schema": {
            "type": "object",
            "required": ["dataset_id", "rows"],
            "properties": {
                "dataset_id": {"type": "string"},
                "rows": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "object"}},
                "key": {"type": "string", "description": "Unique column key used to match existing rows for upsert"},
                "schema_revision": {"type": "integer", "minimum": 1},
            },
        },
    },
    {
        "name": "studio_grant_workflow_dataset",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Grant a workflow read, write, or read_write access to a dataset (allow_delete is always false).",
        "input_schema": {
            "type": "object",
            "required": ["dataset_id", "workflow_id"],
            "properties": {
                "dataset_id": {"type": "string"},
                "workflow_id": {"type": "string"},
                "permission": {"type": "string", "enum": ["read", "write", "read_write"], "default": "read"},
            },
        },
    },
    {
        "name": "studio_run_workflow_tests",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Start a workflow test suite run (optionally creating a test case first) or fetch an existing suite result by suite_id.",
        "input_schema": {
            "type": "object",
            "required": ["workflow_id"],
            "properties": {
                "workflow_id": {"type": "string"},
                "suite_id": {"type": "string", "description": "When provided, fetch status and results for an existing suite instead of starting a new run"},
                "create_case": {
                    "type": "object",
                    "description": "Optional test case {name, input, answers, checks} to save before running",
                },
                "test_ids": {"type": "array", "items": {"type": "string"}},
                "mock": {"type": "boolean", "default": True},
                "version": {"type": "integer", "minimum": 1},
            },
        },
    },
    {
        "name": "studio_list_storage_collections",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "List private Storage collections visible to the authenticated user.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
        },
    },
    {
        "name": "studio_list_storage_files",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "List or search ready files in a Storage collection.",
        "input_schema": {
            "type": "object",
            "required": ["collection_id"],
            "properties": {
                "collection_id": {"type": "string"},
                "q": {"type": "string", "maxLength": 255},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
        },
    },
    {
        "name": "studio_read_storage_file",
        "scope": READ_SCOPE,
        "read_only": True,
        "description": "Read metadata and bounded UTF-8 text content of a supported Storage file (.txt, .csv, .md, .json).",
        "input_schema": {
            "type": "object",
            "required": ["collection_id", "file_id"],
            "properties": {
                "collection_id": {"type": "string"},
                "file_id": {"type": "string"},
            },
        },
    },
    {
        "name": "studio_create_storage_collection",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Create a personal or team-scoped Storage collection.",
        "input_schema": {
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string"},
                "team_id": {"type": "string"},
            },
        },
    },
    {
        "name": "studio_upload_storage_text_file",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Upload a bounded UTF-8 text, CSV, Markdown, or JSON file (.txt, .csv, .md, .json) into a Storage collection.",
        "input_schema": {
            "type": "object",
            "required": ["collection_id", "name", "content"],
            "properties": {
                "collection_id": {"type": "string"},
                "name": {"type": "string"},
                "content": {},
                "upload_key": {"type": "string", "maxLength": 128},
            },
        },
    },
    {
        "name": "studio_grant_storage_workflow",
        "scope": WRITE_SCOPE,
        "read_only": False,
        "description": "Grant a workflow read, write, or read_write access to a Storage collection.",
        "input_schema": {
            "type": "object",
            "required": ["collection_id", "workflow_id"],
            "properties": {
                "collection_id": {"type": "string"},
                "workflow_id": {"type": "string"},
                "permission": {"type": "string", "enum": ["read", "write", "read_write"], "default": "read"},
            },
        },
    },
]
