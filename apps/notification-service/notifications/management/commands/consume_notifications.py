import hashlib
import json
import signal
from contextlib import ExitStack
from threading import Event

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from notifications.services import persist, quarantine

SOURCES = ("identity", "work", "requests")


def _consumer_config(source):
    config = {
        "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
        "group.id": getattr(settings, "NOTIFICATION_" + source.upper() + "_KAFKA_GROUP"),
        "enable.auto.commit": False,
        "enable.auto.offset.store": False,
        "auto.offset.reset": "earliest",
        "security.protocol": settings.KAFKA_SECURITY_PROTOCOL,
    }
    if "SASL" in settings.KAFKA_SECURITY_PROTOCOL:
        config.update(
            {
                "sasl.mechanism": settings.KAFKA_SASL_MECHANISM,
                "sasl.username": settings.KAFKA_SASL_USERNAME,
                "sasl.password": settings.KAFKA_SASL_PASSWORD,
            }
        )
    if settings.KAFKA_SSL_CA_LOCATION:
        config["ssl.ca.location"] = settings.KAFKA_SSL_CA_LOCATION
    return config


def _persist_message(source, message):
    if message.error():
        raise RuntimeError("Kafka consumer error")
    try:
        envelope = json.loads(
            message.value(),
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Invalid JSON constant")),
        )
    except (ValueError, TypeError, UnicodeError):
        # Quarantine malformed payload metadata, never raw credentials.
        quarantine(
            source,
            "",
            hashlib.sha256(message.value() or b"").hexdigest(),
            "invalid_json",
        )
    else:
        persist(source, envelope)


class Command(BaseCommand):
    help = "Consume enabled Notification sources in one process, keeping their Kafka groups."

    def add_arguments(self, parser):
        parser.add_argument("--source", choices=SOURCES, help="Limit consumption to one source.")

    def handle(self, *args, **options):
        from confluent_kafka import Consumer

        requested = (options["source"],) if options["source"] else SOURCES
        sources = [
            source
            for source in requested
            if getattr(settings, "NOTIFICATION_" + source.upper() + "_ENABLED")
        ]
        stop = Event()
        previous_handlers = {
            signum: signal.getsignal(signum) for signum in (signal.SIGINT, signal.SIGTERM)
        }

        def request_stop(signum, frame):
            stop.set()

        try:
            for signum in previous_handlers:
                signal.signal(signum, request_stop)
            with ExitStack() as clients:
                consumers = []
                for source in sources:
                    consumer = Consumer(_consumer_config(source))
                    clients.callback(consumer.close)
                    consumer.subscribe([getattr(settings, "KAFKA_" + source.upper() + "_TOPIC")])
                    consumers.append((source, consumer))

                while not stop.is_set():
                    received = False
                    for source, consumer in consumers:
                        if stop.is_set():
                            break
                        # Nonblocking polls keep an idle source from delaying a busy one.
                        message = consumer.poll(0)
                        if message is None:
                            continue
                        received = True
                        close_old_connections()
                        try:
                            _persist_message(source, message)
                            consumer.commit(message=message, asynchronous=False)
                        finally:
                            close_old_connections()
                    if not received:
                        stop.wait(0.1 if consumers else 5)
        finally:
            for signum, handler in previous_handlers.items():
                signal.signal(signum, handler)
