"""Unit tests for pure run planning, validation, wait, and child result helpers."""
import json
from types import SimpleNamespace
import pytest
from app.core.errors import AppError
from app.engine.issues import Issue
from app.services.run_plan import (
    RESPONSE_MAX, approval_node, code_runtime_of, error_event, follow_up_wait,
    human_response, normalise_event, parse_steps, parse_until, request_node,
)
from app.services.run_waits import child_value


def test_error_event_and_normalise_event():
    issue = Issue("NODE_ID_MISSING")
    ev = error_event({"code": "WORKFLOW_INVALID", "message": "Invalid", "details": [issue]})
    assert ev["type"] == "error" and ev["errors"] == [issue]
    assert ev["issues"][0]["code"] == "NODE_ID_MISSING"

    plain = normalise_event({"type": "error", "node": "n1", "errors": ["boom", "more"]})
    assert plain["error"] == {"code": "NODE_FAILED", "message": "boom", "details": ["boom", "more"]}


def test_human_response_validation():
    assert human_response(True) == "approved"
    assert human_response(False) == "rejected"
    assert human_response("ok") == "ok"
    assert human_response({"answer": "yes"}, allow_form=True) == {"answer": "yes"}

    with pytest.raises(AppError) as exc:
        human_response({"bad": float("nan")}, allow_form=True)
    assert exc.value.code == "RUN_RESPONSE_INVALID"

    with pytest.raises(AppError) as exc:
        human_response("x" * (RESPONSE_MAX + 1))
    assert exc.value.code == "RUN_RESPONSE_INVALID"


def test_wait_and_step_helpers():
    assert request_node({"node": "ask1"}) == "ask1"
    assert request_node({"node": ""}) is None

    cp_one = {"waits": [{"kind": "approval", "node": "a1", "prompt": "Approve?"}]}
    cp_many = {"waits": [{"kind": "approval", "node": "a1"}, {"kind": "approval", "node": "a2"}]}
    assert approval_node(cp_one, None) == "a1"
    assert approval_node(cp_many, "a2") == "a2"
    with pytest.raises(AppError):
        approval_node(cp_many, None)
    with pytest.raises(AppError):
        approval_node(cp_many, "missing")

    follow = follow_up_wait({"waits": [{"kind": "child", "node": "c1", "run_id": "r1"}, {"kind": "approval", "node": "a1", "prompt": "Go?"}]})
    assert follow["node"] == "a1" and follow["prompt"] == "Go?"

    assert parse_steps({}) == None
    assert parse_steps({"steps": 2}) == 2
    with pytest.raises(AppError):
        parse_steps({"steps": True})
    assert parse_until({"until": "n2"}) == "n2"
    with pytest.raises(AppError):
        parse_until({"until": ""})


def test_code_runtime_of_and_child_value():
    assert code_runtime_of([]) is None
    assert code_runtime_of([{"code_output": {"runtime": "docker"}}]) == "docker"
    assert code_runtime_of([{"code_output": {"runtime": "docker"}}, {"code_output": {"runtime": "subprocess"}}]) == "subprocess"

    row = SimpleNamespace(
        id="c1",
        workflow_id="wf1",
        status="error",
        tokens_in=3,
        tokens_out=4,
        cost_usd=0.01,
        final_state=json.dumps({"ok": False}),
        events=json.dumps([{"type": "error", "error": {"message": "failed"}}]),
    )
    val = child_value(row)
    assert val["child_run_id"] == "c1"
    assert val["error"] == "failed"
    assert val["usage"]["tokens"] == 7
