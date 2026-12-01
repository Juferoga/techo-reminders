import re

from techo_reminders.observability.context import REQUEST_ID_SHAPE, TRACEPARENT_SHAPE, new_context


def test_preserves_valid_request_id_and_traceparent() -> None:
    traceparent = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    ctx = new_context(request_id="req-demo-01", traceparent=traceparent)
    assert ctx.request_id == "req-demo-01"
    assert ctx.traceparent == traceparent
    child = ctx.child_traceparent()
    assert TRACEPARENT_SHAPE.fullmatch(child)
    assert child.startswith("00-4bf92f3577b34da6a3ce929d0e0e4736-")
    assert child.endswith("-01")
    assert child != traceparent


def test_replaces_invalid_request_id_and_traceparent() -> None:
    ctx = new_context(
        request_id="invalido con espacios!",
        traceparent="00-00000000000000000000000000000000-00f067aa0ba902b7-01",
    )
    assert REQUEST_ID_SHAPE.fullmatch(ctx.request_id)
    assert re.fullmatch(r"[0-9a-f-]{36}", ctx.request_id)
    assert TRACEPARENT_SHAPE.fullmatch(ctx.traceparent)
    assert ctx.traceparent.endswith("-00")
