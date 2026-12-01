import os
from collections.abc import Mapping
from dataclasses import dataclass

VALID_APP_ENVS = frozenset({"local", "dev", "staging", "prod"})
VALID_PUBLISHERS = frozenset({"sqs-routes", "sns"})
DEFAULT_PORT = 8401
DEFAULT_APP_ENV = "local"
DEFAULT_REMINDER_DAYS = 5
DEFAULT_PAGE_SIZE = 100
DEFAULT_HTTP_TIMEOUT_SECONDS = 10.0
DEFAULT_AWS_REGION = "us-east-1"


class ConfigError(ValueError):
    pass


def _read_optional(environ: Mapping[str, str], name: str) -> str | None:
    value = environ.get(name, "").strip()
    return value or None


def _read_int(
    environ: Mapping[str, str],
    name: str,
    default: int,
    minimum: int,
    maximum: int | None = None,
) -> int:
    raw = _read_optional(environ, name)
    if raw is None:
        return default
    try:
        parsed = int(raw)
    except ValueError as error:
        raise ConfigError(f"{name} debe ser un numero entero") from error
    if parsed < minimum or (maximum is not None and parsed > maximum):
        raise ConfigError(f"{name} esta fuera de rango")
    return parsed


def _read_positive_float(environ: Mapping[str, str], name: str, default: float) -> float:
    raw = _read_optional(environ, name)
    if raw is None:
        return default
    try:
        parsed = float(raw)
    except ValueError as error:
        raise ConfigError(f"{name} debe ser un numero valido") from error
    if parsed <= 0:
        raise ConfigError(f"{name} debe ser mayor que cero")
    return parsed


def _read_http_url(environ: Mapping[str, str], name: str, required: bool) -> str | None:
    value = _read_optional(environ, name)
    if value is None:
        if required:
            raise ConfigError(f"Falta la variable obligatoria {name}")
        return None
    if not (value.startswith("http://") or value.startswith("https://")):
        raise ConfigError(f"{name} debe empezar por http:// o https://")
    return value.rstrip("/")


@dataclass(frozen=True)
class Config:
    port: int
    app_env: str
    payments_url: str
    reminder_days: int
    page_size: int
    http_timeout_seconds: float
    event_publisher: str
    aws_region: str
    sqs_endpoint: str | None
    queue_notifications_url: str | None
    sns_topic_arn: str | None
    event_routes_file: str | None

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Config":
        source = os.environ if environ is None else environ
        port = _read_int(source, "PORT", DEFAULT_PORT, 1, 65535)
        app_env = _read_optional(source, "APP_ENV") or DEFAULT_APP_ENV
        if app_env not in VALID_APP_ENVS:
            raise ConfigError("APP_ENV debe ser local, dev, staging o prod")

        payments_url = _read_http_url(source, "PAYMENTS_URL", required=True)
        assert payments_url is not None

        reminder_days = _read_int(source, "REMINDER_DAYS", DEFAULT_REMINDER_DAYS, 0, 365)
        page_size = _read_int(source, "PAGE_SIZE", DEFAULT_PAGE_SIZE, 1, 100)
        http_timeout_seconds = _read_positive_float(
            source, "HTTP_TIMEOUT_SECONDS", DEFAULT_HTTP_TIMEOUT_SECONDS
        )

        event_publisher = _read_optional(source, "EVENT_PUBLISHER")
        if event_publisher not in VALID_PUBLISHERS:
            raise ConfigError("EVENT_PUBLISHER debe ser sqs-routes o sns")

        aws_region = _read_optional(source, "AWS_REGION") or DEFAULT_AWS_REGION
        sqs_endpoint = _read_http_url(source, "SQS_ENDPOINT", required=False)
        queue_notifications_url = _read_http_url(
            source, "QUEUE_NOTIFICATIONS_URL", required=(event_publisher == "sqs-routes")
        )
        sns_topic_arn = _read_optional(source, "SNS_TOPIC_ARN")
        if event_publisher == "sns" and sns_topic_arn is None:
            raise ConfigError("Falta la variable obligatoria SNS_TOPIC_ARN")

        event_routes_file = _read_optional(source, "EVENT_ROUTES_FILE")

        return cls(
            port=port,
            app_env=app_env,
            payments_url=payments_url,
            reminder_days=reminder_days,
            page_size=page_size,
            http_timeout_seconds=http_timeout_seconds,
            event_publisher=event_publisher,
            aws_region=aws_region,
            sqs_endpoint=sqs_endpoint,
            queue_notifications_url=queue_notifications_url,
            sns_topic_arn=sns_topic_arn,
            event_routes_file=event_routes_file,
        )
