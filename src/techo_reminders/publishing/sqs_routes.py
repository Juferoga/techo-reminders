import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from techo_reminders.publishing.envelope import EVENT_TYPE_REMINDER_DUE, EventEnvelope
from techo_reminders.publishing.port import PublishError

NOTIFICATIONS_QUEUE_NAME = "techo-notification-events"
DEFAULT_ROUTES: dict[str, list[str]] = {
    EVENT_TYPE_REMINDER_DUE: [NOTIFICATIONS_QUEUE_NAME],
}


def load_routes(routes_file: str | None) -> dict[str, list[str]]:
    if routes_file is None:
        return dict(DEFAULT_ROUTES)
    content = Path(routes_file).read_text(encoding="utf-8")
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("El archivo de rutas debe ser un objeto JSON")
    routes: dict[str, list[str]] = {}
    for event_type, queues in parsed.items():
        if not isinstance(event_type, str) or not isinstance(queues, list):
            raise ValueError("Formato invalido en el archivo de rutas")
        routes[event_type] = [str(queue) for queue in queues]
    return routes


class SqsRoutesEventPublisher:
    def __init__(
        self,
        sqs_client: Any,
        queue_urls: Mapping[str, str],
        routes: Mapping[str, list[str]] | None = None,
    ) -> None:
        self._sqs_client = sqs_client
        self._queue_urls = dict(queue_urls)
        self._routes = dict(DEFAULT_ROUTES if routes is None else routes)

    def publish(self, envelope: EventEnvelope) -> None:
        queue_names = self._routes.get(envelope.event_type, ())
        if not queue_names:
            raise PublishError(f"No hay ruta configurada para el evento {envelope.event_type}")
        body = json.dumps(envelope.to_dict(), separators=(",", ":"))
        attributes = {
            "eventType": {
                "DataType": "String",
                "StringValue": envelope.event_type,
            }
        }
        for queue_name in queue_names:
            queue_url = self._queue_urls.get(queue_name)
            if not queue_url:
                raise PublishError(f"No hay URL configurada para la cola {queue_name}")
            try:
                self._sqs_client.send_message(
                    QueueUrl=queue_url,
                    MessageBody=body,
                    MessageAttributes=attributes,
                )
            except (BotoCoreError, ClientError) as error:
                raise PublishError("No fue posible enviar el evento a SQS") from error
