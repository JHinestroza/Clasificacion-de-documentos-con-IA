"""Failed-attempt notifications: identifiers only, confirmed verified AMQPS publication."""

from typing import Any

from kombu.entity import Exchange, Queue
from kombu.messaging import Producer

from document_platform.config import Settings
from document_platform.domain.processing.models import CAUSES, Record
from document_platform.infrastructure.messaging.connection import broker_connection
from document_platform.infrastructure.messaging.intake import TEST_QUEUE, intake_queue

FAILED_QUEUE = "document_platform.failed"


def publish_failure(settings: Settings, event: Record) -> None:
    intake_queue(settings)  # Enforce the same approved topology and test-database boundary.
    queue_name = (
        TEST_QUEUE if settings.db_name.startswith("document_platform_test_") else FAILED_QUEUE
    )
    payload = event["payload"]
    if (
        set(payload)
        != {
            "version",
            "event_id",
            "job_id",
            "document_id",
            "fonds_id",
            "batch_id",
            "correlation_id",
            "reason",
        }
        or payload["reason"] not in CAUSES
    ):
        raise ValueError("Invalid failure notification")
    returned = []

    def on_return(*args: Any, **kwargs: Any) -> None:
        returned.append(True)

    with broker_connection(settings) as connection:
        connection.connect()
        with connection.channel() as channel:
            exchange = Exchange("document_platform.tasks", type="direct", durable=True)  # type: ignore[no-untyped-call]
            queue = Queue(queue_name, exchange=exchange, routing_key=queue_name, durable=True)  # type: ignore[no-untyped-call]
            queue(channel).declare()  # type: ignore[no-untyped-call]
            producer = Producer(channel, on_return=on_return)  # type: ignore[no-untyped-call]
            producer.publish(
                payload,
                exchange=exchange,
                routing_key=queue_name,
                serializer="json",
                delivery_mode=2,
                mandatory=True,
                retry=False,
            )  # type: ignore[no-untyped-call]
            if returned:
                raise ConnectionError("Failure notification had no route")
