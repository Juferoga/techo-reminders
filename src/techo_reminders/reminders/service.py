from dataclasses import dataclass
from datetime import date

from techo_reminders.clock import Clock
from techo_reminders.observability.context import RequestContext
from techo_reminders.observability.metrics import Metrics
from techo_reminders.payments.port import InvoicesGateway
from techo_reminders.publishing.envelope import build_reminder_envelope
from techo_reminders.publishing.port import EventPublisher


@dataclass(frozen=True)
class ReminderRunResult:
    as_of: date
    evaluated: int
    published: int
    skipped: int

    def to_dict(self) -> dict[str, object]:
        return {
            "asOf": self.as_of.isoformat(),
            "evaluated": self.evaluated,
            "published": self.published,
            "skipped": self.skipped,
        }


class ReminderService:
    def __init__(
        self,
        invoices_gateway: InvoicesGateway,
        publisher: EventPublisher,
        clock: Clock,
        reminder_days: int,
        metrics: Metrics | None = None,
    ) -> None:
        self._invoices_gateway = invoices_gateway
        self._publisher = publisher
        self._clock = clock
        self._reminder_days = reminder_days
        self._metrics = metrics

    def run(
        self,
        context: RequestContext,
        as_of: date | None = None,
    ) -> ReminderRunResult:
        reference_date = self._clock.today() if as_of is None else as_of
        try:
            invoices = self._invoices_gateway.list_due_invoices(self._reminder_days, context)
            published = 0
            skipped = 0
            for invoice in invoices:
                if invoice.pending_amount <= 0:
                    skipped += 1
                    if self._metrics is not None:
                        self._metrics.invoices_skipped.inc()
                    continue
                days_until_due = (invoice.due_date - reference_date).days
                envelope = build_reminder_envelope(
                    invoice=invoice,
                    reference_date=reference_date,
                    days_until_due=days_until_due,
                    occurred_at=self._clock.now(),
                    request_id=context.request_id,
                    traceparent=context.child_traceparent(),
                )
                self._publisher.publish(envelope)
                published += 1
                if self._metrics is not None:
                    self._metrics.events_published.labels(envelope.event_type).inc()
            if self._metrics is not None:
                self._metrics.runs.labels("ok").inc()
            return ReminderRunResult(
                as_of=reference_date,
                evaluated=len(invoices),
                published=published,
                skipped=skipped,
            )
        except Exception:
            if self._metrics is not None:
                self._metrics.runs.labels("error").inc()
            raise
