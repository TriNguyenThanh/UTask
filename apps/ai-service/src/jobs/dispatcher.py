"""Process dispatcher, scale được nhờ delivery lease trong PostgreSQL."""

import logging
import time
from uuid import UUID

from application.dispatch import RequestDispatcher
from config import get_settings
from infrastructure.bootstrap import build_repository
from infrastructure.observability import configure_service_logging
from models.logging_context import log_event, traceback_frames

from .celery_app import celery_app

logger = logging.getLogger(__name__)


class CeleryPublisher:
    def publish(self, request_id: UUID):
        celery_app.send_task(
            "utask_ai.execute_request", args=[str(request_id)], task_id=str(request_id), retry=False
        )


def main():
    settings = get_settings()
    configure_service_logging(settings.log_level)
    repository, engine = build_repository(settings)
    dispatcher = RequestDispatcher(repository, CeleryPublisher(), settings.max_dispatch_attempts)
    try:
        while True:
            try:
                dispatcher.dispatch_once()
            except Exception as exc:
                log_event(
                    logger,
                    logging.ERROR,
                    "dispatch_loop_error",
                    exc_type=type(exc).__name__,
                    frames=traceback_frames(exc),
                )
            time.sleep(settings.dispatch_interval_seconds)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
