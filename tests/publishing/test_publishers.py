import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError

from techo_reminders.clock import BOGOTA_ZONE
from techo_reminders.payments.port import DueInvoice
from techo_reminders.publishing.envelope import (
    EVENT_TYPE_REMINDER_DUE,
    build_event_id,
    build_reminder_envelope,
)
from techo_reminders.publishing.port import PublishError
from techo_reminders.publishing.sns import SnsEventPublisher
from techo_reminders.publishing.sqs_routes import (
    NOTIFICATIONS_QUEUE_NAME,
    SqsRoutesEventPublisher,
    load_routes,
)


class FakeSqsClient:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sent: list[dict[str, Any]] = []

    def send_message(self, **kwargs: Any) -> dict[str, Any]:
        if self.fail:
            raise ClientError({"Error": {"Code": "InternalError", "Message": "fail"}}, "SendMessage")
        self.sent.append(kwargs)
        return {"MessageId": "msg-1"}


class FakeSnsClient:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.published: list[dict[str, Any]] = []

    def publish(self, **kwargs: Any) -> dict[str, Any]:
        if self.fail:
            raise ClientError({"Error": {"Code": "InternalError", "Message": "fail"}}, "Publish")
        self.published.append(kwargs)
        return {"MessageId": "msg-2"}


def _sample_envelope():
    invoice = DueInvoice(
        invoice_id="11111111-1111-4111-8111-111111111111",
        tenant_user_id="ana.torres",
        period="2026-12",
        pending_amount=850000,
        due_date=date(2026, 12, 5),
    )
    return build_reminder_envelope(
        invoice=invoice,
        reference_date=date(2026, 12, 1),
        days_until_due=4,
        occurred_at=datetime(2026, 12, 1, 8, 0, tzinfo=BOGOTA_ZONE),
        request_id="req-pub-1",
        traceparent="00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-00",
    )


def test_event_id_is_deterministic_per_invoice_and_day() -> None:
    same_a = build_event_id("inv-1", date(2026, 12, 1))
    same_b = build_event_id("inv-1", date(2026, 12, 1))
    next_day = build_event_id("inv-1", date(2026, 12, 2))
    other_invoice = build_event_id("inv-2", date(2026, 12, 1))
    assert same_a == same_b
    assert same_a != next_day
    assert same_a != other_invoice


def test_sqs_routes_publishes_envelope_with_event_type_attribute(tmp_path: Path) -> None:
    routes_file = tmp_path / "rutas.json"
    routes_file.write_text(json.dumps({EVENT_TYPE_REMINDER_DUE: [NOTIFICATIONS_QUEUE_NAME]}), encoding="utf-8")
    routes = load_routes(str(routes_file))
    sqs = FakeSqsClient()
    publisher = SqsRoutesEventPublisher(
        sqs_client=sqs,
        queue_urls={NOTIFICATIONS_QUEUE_NAME: "http://queue:9324/000000000000/techo-notification-events"},
        routes=routes,
    )
    envelope = _sample_envelope()
    publisher.publish(envelope)

    assert len(sqs.sent) == 1
    sent = sqs.sent[0]
    assert sent["QueueUrl"] == "http://queue:9324/000000000000/techo-notification-events"
    assert sent["MessageAttributes"]["eventType"] == {
        "DataType": "String",
        "StringValue": EVENT_TYPE_REMINDER_DUE,
    }
    body = json.loads(sent["MessageBody"])
    assert body["eventId"] == envelope.event_id
    assert body["source"] == "reminders"
    assert body["version"] == 1
    assert body["data"]["daysUntilDue"] == 4


def test_sqs_routes_wraps_errors() -> None:
    envelope = _sample_envelope()
    failing = SqsRoutesEventPublisher(
        sqs_client=FakeSqsClient(fail=True),
        queue_urls={NOTIFICATIONS_QUEUE_NAME: "http://queue:9324/000000000000/techo-notification-events"},
    )
    with pytest.raises(PublishError):
        failing.publish(envelope)

    missing_url = SqsRoutesEventPublisher(sqs_client=FakeSqsClient(), queue_urls={})
    with pytest.raises(PublishError):
        missing_url.publish(envelope)


def test_sns_publishes_envelope_and_wraps_errors() -> None:
    envelope = _sample_envelope()
    sns = FakeSnsClient()
    publisher = SnsEventPublisher(sns_client=sns, topic_arn="arn:aws:sns:us-east-1:000000000000:techo-domain-events")
    publisher.publish(envelope)

    assert len(sns.published) == 1
    sent = sns.published[0]
    assert sent["TopicArn"] == "arn:aws:sns:us-east-1:000000000000:techo-domain-events"
    assert sent["MessageAttributes"]["eventType"]["StringValue"] == EVENT_TYPE_REMINDER_DUE
    assert json.loads(sent["Message"])["eventId"] == envelope.event_id

    failing = SnsEventPublisher(sns_client=FakeSnsClient(fail=True), topic_arn="arn:aws:sns:us-east-1:0:t")
    with pytest.raises(PublishError):
        failing.publish(envelope)
