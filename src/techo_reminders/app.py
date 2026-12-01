import boto3

from techo_reminders.clock import BogotaClock, Clock
from techo_reminders.config import Config
from techo_reminders.observability.metrics import Metrics
from techo_reminders.payments.client import HttpInvoicesGateway
from techo_reminders.publishing.port import EventPublisher
from techo_reminders.publishing.sns import SnsEventPublisher
from techo_reminders.publishing.sqs_routes import (
    NOTIFICATIONS_QUEUE_NAME,
    SqsRoutesEventPublisher,
    load_routes,
)
from techo_reminders.reminders.service import ReminderService


def build_publisher(config: Config) -> EventPublisher:
    if config.event_publisher == "sqs-routes":
        assert config.queue_notifications_url is not None
        sqs_client = boto3.client(
            "sqs",
            region_name=config.aws_region,
            endpoint_url=config.sqs_endpoint,
        )
        routes = load_routes(config.event_routes_file)
        return SqsRoutesEventPublisher(
            sqs_client=sqs_client,
            queue_urls={NOTIFICATIONS_QUEUE_NAME: config.queue_notifications_url},
            routes=routes,
        )
    assert config.sns_topic_arn is not None
    sns_client = boto3.client("sns", region_name=config.aws_region)
    return SnsEventPublisher(sns_client=sns_client, topic_arn=config.sns_topic_arn)


def build_service(
    config: Config,
    metrics: Metrics | None = None,
    clock: Clock | None = None,
) -> ReminderService:
    gateway = HttpInvoicesGateway(
        base_url=config.payments_url,
        page_size=config.page_size,
        timeout_seconds=config.http_timeout_seconds,
    )
    publisher = build_publisher(config)
    active_clock = BogotaClock() if clock is None else clock
    return ReminderService(
        invoices_gateway=gateway,
        publisher=publisher,
        clock=active_clock,
        reminder_days=config.reminder_days,
        metrics=metrics,
    )
