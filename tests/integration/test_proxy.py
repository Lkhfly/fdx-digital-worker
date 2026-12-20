import pytest

from fdx.adapters.harness.proxy import Trace
from fdx.ports.harness import HarnessFailure


def test_rejects_extra_tool_at_proxy():
    trace = Trace(["get_line"], "demo-model", "L1", 6)
    with pytest.raises(HarnessFailure, match="tool_exposure"):
        trace.request({"model": "demo-model", "max_tokens": 20, "tools": [{"name": "bash"}]})


def test_trace_requires_callback_and_followup():
    trace = Trace(["get_line"], "demo-model", "L1", 6)
    trace.request({"model": "demo-model", "max_tokens": 768, "tools": [
        {"name": "get_line", "input_schema": {"properties": {"line_id": {}}, "required": ["line_id"]}}
    ]})
    assert not trace.proven_calls()
