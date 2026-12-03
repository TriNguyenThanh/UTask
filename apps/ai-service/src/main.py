"""Composition API: v1 qua Celery, chat mock dùng executor tạm trong bộ nhớ."""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, suppress

import httpx
from fastapi import FastAPI

from api import router
from api.chat_routes import router as chat_router
from api.exception_handlers import register_exception_handlers
from api.middleware import request_id_middleware
from application import AiApplicationService
from config import Settings, get_settings
from infrastructure.bootstrap import build_repository
from infrastructure.chat_bootstrap import build_chat_application, maintain_chat
from infrastructure.completions import CompletionListener
from infrastructure.context_factory import build_context_adapter
from infrastructure.observability import configure_service_logging
from infrastructure.security import JwtAuthenticator


async def stop_background_task(task):
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def create_app(
    settings: Settings | None = None,
    *,
    application=None,
    authenticator=None,
    completion_listener=None,
    chat_application=None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_service_logging(settings.log_level)
    client = httpx.AsyncClient()
    engine = None
    repository = None
    if application is None:
        repository, engine = build_repository(settings)
        application = AiApplicationService(
            repository,
            build_context_adapter(settings, client),
            settings.sync_timeout_seconds,
            settings.poll_interval_seconds,
        )
        completion_listener = completion_listener or CompletionListener(
            settings.database_url,
            application.accept_completions,
            reconcile_seconds=settings.completion_reconcile_seconds,
        )
    if chat_application is None and settings.chat_enabled:
        if repository is None:
            repository, engine = build_repository(settings)
        chat_application = build_chat_application(settings, repository.sessions)

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as resources:
            if engine:
                resources.callback(engine.dispose)
            resources.push_async_callback(client.aclose)
            if chat_application:
                resources.push_async_callback(chat_application.close)
            if completion_listener:
                listener_task = asyncio.create_task(completion_listener.run())
                resources.push_async_callback(stop_background_task, listener_task)
            if chat_application:
                chat_cleanup = asyncio.create_task(maintain_chat(chat_application))
                resources.push_async_callback(stop_background_task, chat_cleanup)
            yield

    app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
    app.state.application = application
    app.state.authenticator = authenticator or JwtAuthenticator(settings)
    app.state.chat_application = chat_application
    app.state.chat_verify_service_key = (
        settings.chat_verify_service_key.get_secret_value()
        if settings.chat_verify_service_key
        else None
    )
    app.middleware("http")(request_id_middleware)
    register_exception_handlers(app)
    app.include_router(router)
    app.include_router(chat_router)
    return app


app = create_app()
