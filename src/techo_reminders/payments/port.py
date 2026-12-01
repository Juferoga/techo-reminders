from dataclasses import dataclass
from datetime import date
from typing import Protocol

from techo_reminders.observability.context import RequestContext


class UpstreamError(RuntimeError):
    pass


@dataclass(frozen=True)
class DueInvoice:
    invoice_id: str
    tenant_user_id: str
    period: str
    pending_amount: int
    due_date: date


class InvoicesGateway(Protocol):
    def list_due_invoices(
        self, due_within_days: int, context: RequestContext
    ) -> list[DueInvoice]: ...
