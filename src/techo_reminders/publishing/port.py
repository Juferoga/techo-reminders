from typing import Protocol

from techo_reminders.publishing.envelope import EventEnvelope


class PublishError(RuntimeError):
    pass


class EventPublisher(Protocol):
    def publish(self, envelope: EventEnvelope) -> None: ...
