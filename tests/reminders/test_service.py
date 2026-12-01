import uuid
from datetime import date, datetime

import pytest

from techo_reminders.clock import BOGOTA_ZONE
from techo_reminders.observability.context import TRACEPARENT_SHAPE, new_context
from techo_reminders.observability.metrics import Metrics
from techo_reminders.payments.port import DueInvoice, UpstreamError
from techo_reminders.publishing.envelope import EVENT_TYPE_REMINDER_DUE, EventEnvelope
from techo_reminders.reminders.service import ReminderService


class FixedClock:
    def __init__(self, moment: datetime) -> None:
        self._moment = moment

    def now(self) -> datetime:
        return self._moment

    def today(self) -> date:
        return self._moment.date()


class FakeGateway:
    def __init__(self, invoices: list[DueInvoice] | None = None, fail: bool = False) -> None:
        self._invoices = invoices or []
        self._fail = fail
        self.calls: list[int] = []

    def list_due_invoices(self, due_within_days: int, context) -> list[DueInvoice]:
        self.calls.append(due_within_days)
        if self._fail:
            raise UpstreamError("fallo de prueba")
        return list(self._invoices)


class MemoryPublisher:
    def __init__(self) -> None:
        self.envelopes: list[EventEnvelope] = []

    def publish(self, envelope: EventEnvelope) -> None:
        self.envelopes.append(envelope)


def test_publishes_only_positive_pending_invoices_and_computes_days_until_due() -> None:
    invoices = [
        DueInvoice("11111111-1111-4111-8111-111111111111", "ana.torres", "2026-12", 850000, date(2026, 12, 5)),
        DueInvoice("22222222-2222-4222-8222-222222222222", "luis.perez", "2026-12", 0, date(2026, 12, 3)),
        DueInvoice("33333333-3333-4333-8333-333333333333", "sofia.ruiz", "2026-12", 120000, date(2026, 12, 1)),
    ]
    gateway = FakeGateway(invoices)
    publisher = MemoryPublisher()
    metrics = Metrics("sqs-routes")
    clock = FixedClock(datetime(2026, 12, 1, 7, 30, tzinfo=BOGOTA_ZONE))
    service = ReminderService(gateway, publisher, clock, reminder_days=5, metrics=metrics)
    ctx = new_context(request_id="req-service-1")

    result = service.run(ctx)

    assert result.to_dict() == {
        "asOf": "2026-12-01",
        "evaluated": 3,
        "published": 2,
        "skipped": 1,
    }
    assert gateway.calls == [5]
    assert len(publisher.envelopes) == 2

    first = publisher.envelopes[0].to_dict()
    assert uuid.UUID(first["eventId"]).version == 5
    assert first["eventType"] == EVENT_TYPE_REMINDER_DUE
    assert first["version"] == 1
    assert first["occurredAt"] == "2026-12-01T07:30:00-05:00"
    assert first["requestId"] == "req-service-1"
    assert TRACEPARENT_SHAPE.fullmatch(first["traceparent"])
    assert first["source"] == "reminders"
    assert first["data"] == {
        "invoiceId": "11111111-1111-4111-8111-111111111111",
        "tenantUserId": "ana.torres",
        "period": "2026-12",
        "pendingAmount": 850000,
        "dueDate": "2026-12-05",
        "daysUntilDue": 4,
    }
    assert publisher.envelopes[1].data["daysUntilDue"] == 0

    rendered = metrics.render().decode("utf-8")
    assert "reminders_events_published_total{event_type=\"rent.reminder-due\"} 2.0" in rendered
    assert "reminders_invoices_skipped_total 1.0" in rendered
    assert "reminders_runs_total{outcome=\"ok\"} 1.0" in rendered


def test_re_running_same_day_produces_same_event_id_and_as_of_overrides_today() -> None:
    invoice = DueInvoice("11111111-1111-4111-8111-111111111111", "ana.torres", "2026-12", 850000, date(2026, 12, 10))
    publisher = MemoryPublisher()
    clock = FixedClock(datetime(2026, 12, 1, 7, 30, tzinfo=BOGOTA_ZONE))
    service = ReminderService(FakeGateway([invoice]), publisher, clock, reminder_days=5)
    ctx = new_context(request_id="req-idem")

    service.run(ctx, as_of=date(2026, 12, 6))
    service.run(ctx, as_of=date(2026, 12, 6))
    service.run(ctx, as_of=date(2026, 12, 7))

    assert publisher.envelopes[0].event_id == publisher.envelopes[1].event_id
    assert publisher.envelopes[0].data["daysUntilDue"] == 4
    assert publisher.envelopes[2].event_id != publisher.envelopes[0].event_id
    assert publisher.envelopes[2].data["daysUntilDue"] == 3


def test_records_error_metric_when_gateway_fails() -> None:
    metrics = Metrics("sns")
    clock = FixedClock(datetime(2026, 12, 1, 7, 30, tzinfo=BOGOTA_ZONE))
    service = ReminderService(FakeGateway(fail=True), MemoryPublisher(), clock, reminder_days=5, metrics=metrics)
    with pytest.raises(UpstreamError):
        service.run(new_context(request_id="req-fail"))
    assert "reminders_runs_total{outcome=\"error\"} 1.0" in metrics.render().decode("utf-8")
