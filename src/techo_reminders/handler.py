from datetime import date
from typing import Any

from techo_reminders.app import build_service
from techo_reminders.config import Config
from techo_reminders.observability.context import new_context
from techo_reminders.reminders.service import ReminderService


class ValidationError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def parse_as_of(value: Any) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("asOf", "asOf debe ser una fecha ISO AAAA-MM-DD")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as error:
        raise ValidationError("asOf", "asOf debe ser una fecha ISO AAAA-MM-DD") from error


def handler(
    event: dict[str, Any] | None,
    context: Any,
    *,
    service: ReminderService | None = None,
) -> dict[str, Any]:
    payload = event if isinstance(event, dict) else {}
    as_of = parse_as_of(payload.get("asOf"))
    raw_request_id = payload.get("requestId")
    if not isinstance(raw_request_id, str):
        aws_request_id = getattr(context, "aws_request_id", None)
        raw_request_id = aws_request_id if isinstance(aws_request_id, str) else None
    raw_traceparent = payload.get("traceparent")
    traceparent = raw_traceparent if isinstance(raw_traceparent, str) else None
    request_context = new_context(request_id=raw_request_id, traceparent=traceparent)
    active_service = service if service is not None else build_service(Config.from_env())
    result = active_service.run(request_context, as_of=as_of)
    return result.to_dict()
