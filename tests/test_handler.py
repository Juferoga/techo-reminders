from datetime import date, datetime
from types import SimpleNamespace

import pytest

from techo_reminders.clock import BOGOTA_ZONE
from techo_reminders.handler import ValidationError, handler
from techo_reminders.payments.port import DueInvoice
from techo_reminders.publishing.envelope import EventEnvelope
from techo_reminders.reminders.service import ReminderService


class FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 1, 9, 0, tzinfo=BOGOTA_ZONE)

    def today(self) -> date:
        return date(2026, 12, 1)


class StaticGateway:
    def list_due_invoices(self, due_within_days: int, context) -> list[DueInvoice]:
        return [
            DueInvoice("11111111-1111-4111-8111-111111111111", "ana.torres", "2026-12", 500000, date(2026, 12, 4))
        ]


class MemoryPublisher:
    def __init__(self) -> None:
        self.items: list[EventEnvelope] = []

    def publish(self, envelope: EventEnvelope) -> None:
        self.items.append(envelope)


def test_handler_runs_with_event_as_of_and_lambda_context() -> None:
    publisher = MemoryPublisher()
    service = ReminderService(StaticGateway(), publisher, FixedClock(), reminder_days=5)
    lambda_ctx = SimpleNamespace(aws_request_id="lambda-req-42")

    output = handler({"asOf": "2026-12-02"}, lambda_ctx, service=service)

    assert output == {"asOf": "2026-12-02", "evaluated": 1, "published": 1, "skipped": 0}
    assert publisher.items[0].request_id == "lambda-req-42"
    assert publisher.items[0].data["daysUntilDue"] == 2


def test_handler_rejects_invalid_as_of() -> None:
    service = ReminderService(StaticGateway(), MemoryPublisher(), FixedClock(), reminder_days=5)
    with pytest.raises(ValidationError):
        handler({"asOf": "01-12-2026"}, None, service=service)
