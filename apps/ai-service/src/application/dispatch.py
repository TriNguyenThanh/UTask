"""Giao job bền vững; lỗi broker không gọi lại workflow."""

import logging
from datetime import UTC, datetime

from models.logging_context import log_event

from .ports import JobPublisher, RequestRepository

logger = logging.getLogger(__name__)


class RequestDispatcher:
    def __init__(
        self, repository: RequestRepository, publisher: JobPublisher, max_attempts: int = 8
    ):
        self.repository = repository
        self.publisher = publisher
        self.max_attempts = max_attempts

    def dispatch_once(self) -> int:
        self.repository.expire(datetime.now(UTC))
        deliveries = self.repository.deliveries(datetime.now(UTC))
        dispatched_count = 0
        failed_count = 0
        for delivery in deliveries:
            if delivery.attempts > self.max_attempts:
                self.repository.delivery_failed(delivery, datetime.now(UTC))
                failed_count += 1
                log_event(
                    logger,
                    logging.WARNING,
                    "dispatch_delivery_exhausted",
                    request_id=delivery.request_id,
                    attempt=delivery.attempts,
                )
                continue
            try:
                self.publisher.publish(delivery.request_id)
            except Exception as exc:
                self.repository.delivery_failed(delivery, datetime.now(UTC))
                failed_count += 1
                log_event(
                    logger,
                    logging.WARNING,
                    "dispatch_delivery_failed",
                    request_id=delivery.request_id,
                    attempt=delivery.attempts,
                    exc_type=type(exc).__name__,
                )
            else:
                self.repository.delivered(delivery, datetime.now(UTC))
                dispatched_count += 1
        if deliveries:
            log_event(
                logger,
                logging.INFO,
                "dispatch_cycle",
                dispatched_count=dispatched_count,
                failed_count=failed_count,
            )
        return len(deliveries)
