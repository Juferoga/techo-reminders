from datetime import date

import httpx
import pytest

from techo_reminders.observability.context import TRACEPARENT_SHAPE, new_context
from techo_reminders.payments.client import HttpInvoicesGateway
from techo_reminders.payments.port import UpstreamError


def test_paginates_all_pages_and_sends_required_headers() -> None:
    seen_requests: list[httpx.Request] = []

    def responder(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        page = int(request.url.params["page"])
        assert request.url.params["dueWithinDays"] == "5"
        assert request.url.params["size"] == "2"
        if page == 0:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "11111111-1111-4111-8111-111111111111",
                            "tenantUserId": "ana.torres",
                            "period": "2026-12",
                            "pendingAmount": 850000,
                            "dueDate": "2026-12-05",
                        },
                        {
                            "id": "22222222-2222-4222-8222-222222222222",
                            "tenantUserId": "luis.perez",
                            "period": "2026-12",
                            "pendingAmount": 420000,
                            "dueDate": "2026-12-04",
                        },
                    ],
                    "page": 0,
                    "size": 2,
                    "total": 3,
                },
            )
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "33333333-3333-4333-8333-333333333333",
                        "tenantUserId": "sofia.ruiz",
                        "period": "2026-12",
                        "pendingAmount": 600000,
                        "dueDate": "2026-12-06",
                    }
                ],
                "page": 1,
                "size": 2,
                "total": 3,
            },
        )

    transport = httpx.MockTransport(responder)
    with httpx.Client(transport=transport) as client:
        gateway = HttpInvoicesGateway("http://payments:8202", page_size=2, client=client)
        ctx = new_context(
            request_id="req-reminders-1",
            traceparent="00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
        )
        invoices = gateway.list_due_invoices(5, ctx)

    assert len(invoices) == 3
    assert invoices[0].due_date == date(2026, 12, 5)
    assert invoices[2].tenant_user_id == "sofia.ruiz"
    assert len(seen_requests) == 2
    for req in seen_requests:
        assert req.headers["X-Client"] == "job"
        assert req.headers["X-Request-Id"] == "req-reminders-1"
        assert TRACEPARENT_SHAPE.fullmatch(req.headers["traceparent"])
        assert req.headers["traceparent"].startswith("00-4bf92f3577b34da6a3ce929d0e0e4736-")


def test_raises_upstream_error_on_non_200_or_network_failure() -> None:
    ctx = new_context(request_id="req-err")
    transport_500 = httpx.MockTransport(lambda request: httpx.Response(503, json={"detail": "down"}))
    with httpx.Client(transport=transport_500) as client:
        gateway = HttpInvoicesGateway("http://payments:8202", client=client)
        with pytest.raises(UpstreamError):
            gateway.list_due_invoices(5, ctx)

    def raise_connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with httpx.Client(transport=httpx.MockTransport(raise_connect)) as client:
        gateway = HttpInvoicesGateway("http://payments:8202", client=client)
        with pytest.raises(UpstreamError):
            gateway.list_due_invoices(5, ctx)


def test_raises_upstream_error_on_invalid_payload() -> None:
    ctx = new_context(request_id="req-bad")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"items": [{"id": "x"}], "total": 1}))
    with httpx.Client(transport=transport) as client:
        gateway = HttpInvoicesGateway("http://payments:8202", client=client)
        with pytest.raises(UpstreamError):
            gateway.list_due_invoices(5, ctx)
