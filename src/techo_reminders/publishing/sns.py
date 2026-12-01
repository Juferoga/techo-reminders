import json
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from techo_reminders.publishing.envelope import EventEnvelope
from techo_reminders.publishing.port import PublishError


class SnsEventPublisher:
    def __init__(self, sns_client: Any, topic_arn: str) -> None:
        self._sns_client = sns_client
        self._topic_arn = topic_arn

    def publish(self, envelope: EventEnvelope) -> None:
        body = json.dumps(envelope.to_dict(), separators=(",", ":"))
        attributes = {
            "eventType": {
                "DataType": "String",
                "StringValue": envelope.event_type,
            }
        }
        try:
            self._sns_client.publish(
                TopicArn=self._topic_arn,
                Message=body,
                MessageAttributes=attributes,
            )
        except (BotoCoreError, ClientError) as error:
            raise PublishError("No fue posible publicar el evento en SNS") from error
