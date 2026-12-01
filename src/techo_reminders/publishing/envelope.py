import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from techo_reminders.payments.port import DueInvoice

EVENT_TYPE_REMINDER_DUE = "rent.reminder-due"
EVENT_VERSION = 1
EVENT_SOURCE = "reminders"
REMINDER_EVENT_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_DNS, "techo.reminders.rent-reminder-due")


def build_event_id(invoice_id: str, reference_date: date) -> str:
    return str(uuid.uuid5(REMINDER_EVENT_NAMESPACE, f"{invoice_id}:{reference_date.isoformat()}"))


@dataclass(frozen=True)
class EventEnvelope:
    event_id: str
    event_type: str
    version: int
    occurred_at: str
    request_id: str
    traceparent: str
    source: str
    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "eventId": self.event_id,
            "eventType": self.event_type,
            "version": self.version,
            "occurredAt": self.occurred_at,
            "requestId": self.request_id,
            "traceparent": self.traceparent,
            "source": self.source,
            "data": dict(self.data),
        }


def build_reminder_envelope(
    invoice: DueInvoice,
    reference_date: date,
    days_until_due: int,
    occurred_at: datetime,
    request_id: str,
    traceparent: str,
) -> EventEnvelope:
    return EventEnvelope(
        event_id=build_event_id(invoice.invoice_id, reference_date),
        event_type=EVENT_TYPE_REMINDER_DUE,
        version=EVENT_VERSION,
        occurred_at=occurred_at.isoformat(),
        request_id=request_id,
        traceparent=traceparent,
        source=EVENT_SOURCE,
        data={
            "invoiceId": invoice.invoice_id,
            "tenantUserId": invoice.tenant_user_id,
            "period": invoice.period,
            "pendingAmount": invoice.pending_amount,
            "dueDate": invoice.due_date.isoformat(),
            "daysUntilDue": days_until_due,
        },
    )
