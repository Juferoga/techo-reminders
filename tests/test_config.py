import pytest

from techo_reminders.config import Config, ConfigError


def test_loads_sqs_routes_configuration_with_defaults() -> None:
    config = Config.from_env(
        {
            "PAYMENTS_URL": "http://payments:8202/",
            "EVENT_PUBLISHER": "sqs-routes",
            "SQS_ENDPOINT": "http://queue:9324/",
            "QUEUE_NOTIFICATIONS_URL": "http://queue:9324/000000000000/techo-notification-events",
        }
    )
    assert config.port == 8401
    assert config.app_env == "local"
    assert config.payments_url == "http://payments:8202"
    assert config.reminder_days == 5
    assert config.page_size == 100
    assert config.event_publisher == "sqs-routes"
    assert config.aws_region == "us-east-1"
    assert config.sqs_endpoint == "http://queue:9324"
    assert config.queue_notifications_url == "http://queue:9324/000000000000/techo-notification-events"
    assert config.sns_topic_arn is None


def test_loads_sns_configuration() -> None:
    config = Config.from_env(
        {
            "PORT": "8499",
            "APP_ENV": "prod",
            "PAYMENTS_URL": "https://payments.internal",
            "REMINDER_DAYS": "3",
            "PAGE_SIZE": "50",
            "HTTP_TIMEOUT_SECONDS": "4.5",
            "EVENT_PUBLISHER": "sns",
            "AWS_REGION": "us-east-1",
            "SNS_TOPIC_ARN": "arn:aws:sns:us-east-1:000000000000:techo-domain-events",
        }
    )
    assert config.port == 8499
    assert config.app_env == "prod"
    assert config.reminder_days == 3
    assert config.page_size == 50
    assert config.http_timeout_seconds == 4.5
    assert config.sns_topic_arn == "arn:aws:sns:us-east-1:000000000000:techo-domain-events"


@pytest.mark.parametrize(
    "env",
    [
        {"EVENT_PUBLISHER": "sqs-routes", "QUEUE_NOTIFICATIONS_URL": "http://queue:9324/q"},
        {"PAYMENTS_URL": "ftp://payments:8202", "EVENT_PUBLISHER": "sqs-routes", "QUEUE_NOTIFICATIONS_URL": "http://queue:9324/q"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "invalid"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "sqs-routes"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "sns"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "sns", "SNS_TOPIC_ARN": "arn:t", "APP_ENV": "qa"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "sns", "SNS_TOPIC_ARN": "arn:t", "PORT": "abc"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "sns", "SNS_TOPIC_ARN": "arn:t", "REMINDER_DAYS": "-1"},
        {"PAYMENTS_URL": "http://payments:8202", "EVENT_PUBLISHER": "sns", "SNS_TOPIC_ARN": "arn:t", "HTTP_TIMEOUT_SECONDS": "0"},
    ],
)
def test_rejects_invalid_configuration(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        Config.from_env(env)
