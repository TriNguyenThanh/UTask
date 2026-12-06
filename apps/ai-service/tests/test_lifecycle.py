import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

import main


@pytest.mark.parametrize("case", ["ok", "app_error", "close_error"])
async def test_chat_lifespan_releases_http_and_database_even_on_failure(monkeypatch, case):
    client = Mock(aclose=AsyncMock())
    if case == "close_error":
        client.aclose.side_effect = RuntimeError("close failed")
    engine = Mock()
    chat = Mock(close=AsyncMock())
    stopped = asyncio.Event()

    async def cleanup(application):
        assert application is chat
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(main.httpx, "AsyncClient", lambda: client)
    monkeypatch.setattr(main, "build_sessions", lambda settings: (Mock(), engine))
    monkeypatch.setattr(main, "build_chat_application", lambda *args: chat)
    monkeypatch.setattr(main, "maintain_chat", cleanup)
    app = main.create_app()

    async def lifespan():
        async with app.router.lifespan_context(app):
            await asyncio.sleep(0)
            if case == "app_error":
                raise RuntimeError("app failed")

    if case == "ok":
        await lifespan()
    else:
        with pytest.raises(RuntimeError):
            await lifespan()
    client.aclose.assert_awaited_once()
    chat.close.assert_awaited_once()
    engine.dispose.assert_called_once()
    assert stopped.is_set()


def test_chat_bootstraps_with_shared_sessions_and_no_legacy_routes(monkeypatch):
    sessions, engine, chat = Mock(), Mock(), Mock()
    client = Mock(aclose=AsyncMock())
    factory = Mock(return_value=(sessions, engine))
    build = Mock(return_value=chat)
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda: client)
    monkeypatch.setattr(main, "build_sessions", factory)
    monkeypatch.setattr(main, "build_chat_application", build)
    app = main.create_app()
    assert app.state.chat_application is chat
    build.assert_called_once_with(factory.call_args.args[0], sessions, client)
    paths = app.openapi()["paths"]
    assert "/healthz" in paths
    assert "/api/ai/v1/chat/turns" in paths
    assert not any("/requests" in path or "verify-proposal" in path for path in paths)


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/api/ai/v1/requests"),
        ("GET", "/api/ai/v1/requests/11111111-1111-4111-8111-111111111111"),
        (
            "POST",
            "/api/ai/v1/internal/requests/11111111-1111-4111-8111-111111111111/verify-proposal",
        ),
    ],
)
async def test_removed_request_endpoints_return_404(method, path):
    import httpx
    from fixtures.chat import chat_service

    app = main.create_app(chat_application=chat_service())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.request(method, path, json={})
    assert response.status_code == 404
