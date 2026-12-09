"""Source isolation, durable commits and shutdown for the combined Kafka process."""

import hashlib
import json
import signal
from itertools import product
from unittest.mock import Mock, call, patch

import pytest
from django.core.management import call_command

from notifications.management.commands import consume_notifications
from notifications.models import Inbox, Quarantine
from tests.fixtures.events import encrypted_mail, event

pytestmark = pytest.mark.unit


def test_enabled_sources_keep_groups_and_persist_before_their_own_commit(kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    order = []
    for source, consumer in runtime.consumers.items():
        message = Mock()
        message.error.return_value = None
        message.value.return_value = json.dumps({"source": source}).encode()
        consumer.poll.side_effect = [message, None]

        def committed(*, message, asynchronous, source=source):
            assert asynchronous is False
            assert order[-1] == ("persist", source)
            order.append(("commit", source))
            if source == "requests":
                runtime.stop.set()

        consumer.commit.side_effect = committed

    def persisted(source, envelope):
        assert source == envelope["source"]
        order.append(("persist", source))

    with patch.object(consume_notifications, "persist", side_effect=persisted):
        call_command("consume_notifications")

    assert order == [
        (step, source)
        for source in ("identity", "work", "requests")
        for step in ("persist", "commit")
    ]
    assert [entry.args[0]["group.id"] for entry in runtime.factory.call_args_list] == [
        "identity-group",
        "work-group",
        "requests-group",
    ]
    for source, consumer in runtime.consumers.items():
        consumer.subscribe.assert_called_once_with([source + ".events"])
        consumer.close.assert_called_once()
    for entry in runtime.factory.call_args_list:
        assert entry.args[0]["enable.auto.commit"] is False
        assert entry.args[0]["enable.auto.offset.store"] is False


@pytest.mark.parametrize("enabled", list(product((False, True), repeat=3)))
def test_disabled_sources_never_create_clients(enabled, settings, kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    for source, active in zip(runtime.consumers, enabled, strict=True):
        setattr(settings, "NOTIFICATION_" + source.upper() + "_ENABLED", active)
    with patch.object(runtime.stop, "wait", side_effect=lambda timeout: runtime.stop.set()):
        call_command("consume_notifications")
    assert runtime.factory.call_count == sum(enabled)
    for source, active in zip(runtime.consumers, enabled, strict=True):
        assert runtime.consumers[source].subscribe.call_count == int(active)
        assert runtime.consumers[source].close.call_count == int(active)


def test_single_source_option_still_honors_rollout_flag(settings, kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    settings.NOTIFICATION_WORK_ENABLED = False
    with patch.object(runtime.stop, "wait", side_effect=lambda timeout: runtime.stop.set()):
        call_command("consume_notifications", source="work")
    runtime.factory.assert_not_called()


@pytest.mark.parametrize("source", ["identity", "work", "requests"])
def test_single_source_option_only_subscribes_selected_source(source, kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    with patch.object(runtime.stop, "wait", side_effect=lambda timeout: runtime.stop.set()):
        call_command("consume_notifications", source=source)
    runtime.factory.assert_called_once()
    runtime.consumers[source].subscribe.assert_called_once_with([source + ".events"])


@pytest.mark.parametrize("operation", ["persist", "quarantine", "commit", "poll"])
def test_processing_failure_closes_all_clients_without_advancing_failed_message(
    operation, kafka_consumer_runtime
):
    runtime = kafka_consumer_runtime
    consumer = runtime.consumers["identity"]
    message = Mock()
    message.error.return_value = None
    message.value.return_value = b"invalid" if operation == "quarantine" else b"{}"
    consumer.poll.return_value = message
    if operation in {"poll", "commit"}:
        getattr(consumer, operation).side_effect = RuntimeError("fixture failure")
    persist_effect = RuntimeError("fixture failure") if operation == "persist" else None
    quarantine_effect = RuntimeError("fixture failure") if operation == "quarantine" else None
    with (
        patch.object(consume_notifications, "persist", side_effect=persist_effect),
        patch.object(consume_notifications, "quarantine", side_effect=quarantine_effect),
        pytest.raises(RuntimeError, match="fixture failure"),
    ):
        call_command("consume_notifications")
    assert consumer.commit.call_count == int(operation == "commit")
    for client in runtime.consumers.values():
        client.close.assert_called_once()
    runtime.consumers["work"].poll.assert_not_called()


@pytest.mark.parametrize("failure", ["construct", "subscribe"])
def test_startup_failure_closes_already_created_clients(failure, kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    if failure == "construct":
        runtime.factory.side_effect = [runtime.consumers["identity"], RuntimeError("startup")]
    else:
        runtime.consumers["work"].subscribe.side_effect = RuntimeError("startup")
    with pytest.raises(RuntimeError, match="startup"):
        call_command("consume_notifications")
    runtime.consumers["identity"].close.assert_called_once()
    assert runtime.consumers["work"].close.call_count == int(failure == "subscribe")
    runtime.consumers["requests"].close.assert_not_called()


def test_one_close_failure_still_closes_other_clients(kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    runtime.consumers["requests"].close.side_effect = RuntimeError("close")
    with (
        patch.object(runtime.stop, "wait", side_effect=lambda timeout: runtime.stop.set()),
        pytest.raises(RuntimeError, match="close"),
    ):
        call_command("consume_notifications")
    for consumer in runtime.consumers.values():
        consumer.close.assert_called_once()


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT])
def test_stop_signal_finishes_current_message_closes_clients_and_restores_handlers(
    signum, kafka_consumer_runtime
):
    runtime = kafka_consumer_runtime
    previous = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    message = Mock()
    message.error.return_value = None
    message.value.return_value = b"{}"
    runtime.consumers["identity"].poll.return_value = message
    with patch.object(
        consume_notifications, "persist", side_effect=lambda *_: signal.raise_signal(signum)
    ):
        call_command("consume_notifications")
    runtime.consumers["identity"].commit.assert_called_once_with(
        message=message, asynchronous=False
    )
    runtime.consumers["work"].poll.assert_not_called()
    for consumer in runtime.consumers.values():
        consumer.close.assert_called_once()
    assert {number: signal.getsignal(number) for number in previous} == previous


def test_idle_source_does_not_block_busy_sources(kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    message = Mock()
    message.error.return_value = None
    message.value.return_value = b"{}"
    runtime.consumers["requests"].poll.return_value = message
    runtime.consumers["requests"].commit.side_effect = lambda **_: runtime.stop.set()
    with patch.object(consume_notifications, "persist"), patch.object(runtime.stop, "wait") as wait:
        call_command("consume_notifications")
    wait.assert_not_called()
    for consumer in runtime.consumers.values():
        consumer.poll.assert_called_once_with(0)


def test_kafka_record_error_is_not_committed(kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    runtime.consumers["identity"].poll.return_value = Mock(error=lambda: "fixture error")
    with pytest.raises(RuntimeError, match="Kafka consumer error"):
        call_command("consume_notifications")
    runtime.consumers["identity"].commit.assert_not_called()
    for consumer in runtime.consumers.values():
        consumer.close.assert_called_once()


def test_sasl_and_ca_configuration_reaches_every_enabled_client(settings, kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    settings.KAFKA_SECURITY_PROTOCOL = "SASL_SSL"
    settings.KAFKA_SASL_MECHANISM = "SCRAM-SHA-512"
    settings.KAFKA_SASL_USERNAME = "fixture-user"
    settings.KAFKA_SASL_PASSWORD = "fixture-password"
    settings.KAFKA_SSL_CA_LOCATION = "/fixture/ca.pem"
    with patch.object(runtime.stop, "wait", side_effect=lambda timeout: runtime.stop.set()):
        call_command("consume_notifications")
    for entry in runtime.factory.call_args_list:
        assert entry.args[0] | {"group.id": "source-group"} == {
            "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
            "group.id": "source-group",
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "auto.offset.reset": "earliest",
            "security.protocol": "SASL_SSL",
            "sasl.mechanism": "SCRAM-SHA-512",
            "sasl.username": "fixture-user",
            "sasl.password": "fixture-password",
            "ssl.ca.location": "/fixture/ca.pem",
        }


@pytest.mark.django_db(transaction=True)
def test_all_sources_store_inbox_before_their_offsets_are_committed(
    kafka_consumer_runtime, student_account_event
):
    runtime = kafka_consumer_runtime
    payloads = {"identity": encrypted_mail(), "work": event(), "requests": student_account_event}
    for source, payload in payloads.items():
        message = Mock()
        message.error.return_value = None
        message.value.return_value = json.dumps(payload).encode()
        runtime.consumers[source].poll.return_value = message

        def committed(*, message, asynchronous, payload=payload, source=source):
            assert asynchronous is False
            assert Inbox.objects.filter(event_id=payload["event_id"]).exists()
            if source == "requests":
                runtime.stop.set()

        runtime.consumers[source].commit.side_effect = committed
    call_command("consume_notifications")
    assert Inbox.objects.count() == 3


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("payload", [b"invalid", b"NaN", b'"\xff"', None])
def test_invalid_json_is_durably_quarantined_before_commit(payload, kafka_consumer_runtime):
    runtime = kafka_consumer_runtime
    message = Mock()
    message.error.return_value = None
    message.value.return_value = payload
    consumer = runtime.consumers["identity"]
    consumer.poll.return_value = message

    def committed(**_):
        row = Quarantine.objects.get()
        assert row.source == "identity"
        assert row.reason == "invalid_json"
        assert row.fingerprint == hashlib.sha256(payload or b"").hexdigest()
        runtime.stop.set()

    consumer.commit.side_effect = committed
    call_command("consume_notifications")
    consumer.commit.assert_has_calls([call(message=message, asynchronous=False)])
