"""Composition API hội thoại với kho kế hoạch PostgreSQL riêng của AI."""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, suppress

import httpx
from fastapi import FastAPI

from api import router
from api.chat_routes import router as chat_router
from api.exception_handlers import register_exception_handlers
from api.middleware import request_id_middleware
from config import Settings, get_settings
from infrastructure.bootstrap import build_sessions
from infrastructure.chat_bootstrap import (
    build_chat_application,
    build_deadletter_publisher,
    maintain_chat,
)
from infrastructure.observability import configure_service_logging
from infrastructure.security import JwtAuthenticator


async def stop_background_task(task):
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def create_app(
    settings: Settings | None = None,
    *,
    authenticator=None,
    chat_application=None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_service_logging(settings.log_level)
    client = httpx.AsyncClient()
    engine = None
    deadletter_publisher = None
    if chat_application is None:
        sessions, engine = build_sessions(settings)
        chat_application = build_chat_application(settings, sessions, client)
        deadletter_publisher = build_deadletter_publisher(
            settings, sessions, getattr(chat_application, "deadletters", None)
        )

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as resources:
            if engine:
                resources.callback(engine.dispose)
            resources.push_async_callback(client.aclose)
            resources.push_async_callback(chat_application.close)
            chat_cleanup = asyncio.create_task(maintain_chat(chat_application))
            resources.push_async_callback(stop_background_task, chat_cleanup)
            if deadletter_publisher is not None:
                publish_task = asyncio.create_task(deadletter_publisher.run_forever())
                resources.push_async_callback(stop_background_task, publish_task)
            yield

    app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
    app.state.authenticator = authenticator or JwtAuthenticator(settings)
    app.state.chat_application = chat_application
    app.state.work_service_key = (
        settings.work_service_key.get_secret_value() if settings.work_service_key else None
    )
    app.middleware("http")(request_id_middleware)
    register_exception_handlers(app)
    app.include_router(router)
    app.include_router(chat_router)
    return app


app = create_app()
