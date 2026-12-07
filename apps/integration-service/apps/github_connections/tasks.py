from celery import shared_task
from django.conf import settings


@shared_task(ignore_result=True)
def publish_connection_events():
    from .publisher import publish_outbox

    result = publish_outbox()
    # Separate tasks keep each publisher within the worker time budget.
    if settings.NOTIFICATION_REQUESTS_ENABLED:
        publish_notification_events.apply_async(queue="integration")
    return result


@shared_task(ignore_result=True)
def expire_connection_operations():
    from .services import expire_operations

    return expire_operations()


@shared_task(ignore_result=True)
def cleanup_connection_events():
    from .outbox import cleanup_outbox

    return cleanup_outbox()


@shared_task(ignore_result=True)
def publish_notification_events():
    from apps.github_jobs.notification_outbox import publish_notifications

    return publish_notifications()
