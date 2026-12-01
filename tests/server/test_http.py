import io
import json
import threading
from datetime import date, datetime

import httpx
import pytest

from techo_reminders.clock import BOGOTA_ZONE
from techo_reminders.observability.metrics import Metrics
from techo_reminders.payments.port import DueInvoice, UpstreamError
from techo_reminders.publishing.envelope import EventEnvelope
from techo_reminders.reminders.service import ReminderService
from techo_reminders.server.http import create_server


class FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 1, 10, 0, tzinfo=BOGOTA_ZONE)

    def today(self) -> date:
        return date(2026, 12, 1)


class ConfigurableGateway:
    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode

    def list_due_invoices(self, due_within_days: int, context) -> list[DueInvoice]:
        if self.mode == "upstream":
            raise UpstreamError("payments no responde")
        if self.mode == "crash":
            raise RuntimeError("fallo inesperado")
        return [
            DueInvoice("11111111-1111-4111-8111-111111111111", "ana.torres", "2026-12", 750000, date(2026, 12, 4))
        ]


class MemoryPublisher:
    def __init__(self) -> None:
        self.items: list[EventEnvelope] = []

    def publish(self, envelope: EventEnvelope) -> None:
        self.items.append(envelope)


@pytest.fixture
def running_server():
    gateway = ConfigurableGateway()
    publisher = MemoryPublisher()
    metrics = Metrics("sqs-routes")
    logs = io.StringIO()
    service = ReminderService(gateway, publisher, FixedClock(), reminder_days=5, metrics=metrics)
    server = create_server("127.0.0.1", 0, service, metrics, log_stream=logs)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", gateway, publisher, logs
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_health_and_metrics_are_silent(running_server) -> None:
    base_url, _, _, logs = running_server
    health = httpx.get(f"{base_url}/health")
    assert health.status_code == 200
    assert health.json() == {"status": "UP"}
    assert "X-Request-Id" in health.headers

    metrics = httpx.get(f"{base_url}/metrics")
    assert metrics.status_code == 200
    assert "reminders_publisher_info" in metrics.text
    assert logs.getvalue() == ""


def test_invoke_executes_reminders_and_logs_one_json_line(running_server) -> None:
    base_url, _, publisher, logs = running_server
    response = httpx.post(
        f"{base_url}/invoke",
        headers={"X-Request-Id": "req-http-1"},
        json={"asOf": "2026-12-02"},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "req-http-1"
    assert response.json() == {"asOf": "2026-12-02", "evaluated": 1, "published": 1, "skipped": 0}
    assert len(publisher.items) == 1

    lines = [json.loads(line) for line in logs.getvalue().strip().splitlines()]
    assert len(lines) == 1
    assert lines[0]["requestId"] == "req-http-1"
    assert lines[0]["method"] == "POST"
    assert lines[0]["route"] == "/invoke"
    assert lines[0]["status"] == 200
    assert isinstance(lines[0]["durationMs"], float)


def test_invoke_validation_upstream_internal_and_unknown_routes(running_server) -> None:
    base_url, gateway, _, logs = running_server

    bad_date = httpx.post(f"{base_url}/invoke", json={"asOf": "no-es-fecha"})
    assert bad_date.status_code == 400
    assert bad_date.headers["content-type"].startswith("application/problem+json")
    assert bad_date.json()["code"] == "VALIDATION_ERROR"
    assert bad_date.json()["errors"][0]["field"] == "asOf"

    bad_json = httpx.post(f"{base_url}/invoke", content=b"{roto", headers={"Content-Type": "application/json"})
    assert bad_json.status_code == 400
    assert bad_json.json()["code"] == "VALIDATION_ERROR"

    gateway.mode = "upstream"
    upstream = httpx.post(f"{base_url}/invoke")
    assert upstream.status_code == 502
    assert upstream.headers["content-type"].startswith("application/problem+json")
    assert upstream.json()["code"] == "UPSTREAM_ERROR"

    gateway.mode = "crash"
    internal = httpx.post(f"{base_url}/invoke")
    assert internal.status_code == 500
    assert internal.json()["code"] == "INTERNAL_ERROR"
    assert "fallo inesperado" not in internal.text

    not_found = httpx.get(f"{base_url}/error")
    assert not_found.status_code == 404
    assert not_found.headers["content-type"].startswith("application/problem+json")
    assert not_found.json()["code"] == "NOT_FOUND"

    wrong_method = httpx.get(f"{base_url}/invoke")
    assert wrong_method.status_code == 405
    assert wrong_method.headers["content-type"].startswith("application/problem+json")
    assert wrong_method.json()["code"] == "METHOD_NOT_ALLOWED"

    routes_logged = [json.loads(line)["route"] for line in logs.getvalue().strip().splitlines()]
    assert "unmatched" in routes_logged
