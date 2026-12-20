import asyncio

from app.core.request_limits import RequestSizeLimitMiddleware


def test_request_size_middleware_rejects_oversized_content_length():
    captured = []
    async def app(scope, receive, send):
        raise AssertionError("downstream app must not be called")

    middleware = RequestSizeLimitMiddleware(app, max_body_bytes=8)
    scope = {"type": "http", "method": "POST", "path": "/api/test",
             "headers": [(b"content-length", b"9")]}
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}
    async def send(message):
        captured.append(message)
    asyncio.run(middleware(scope, receive, send))
    assert captured[0]["status"] == 413


def test_request_size_middleware_counts_streamed_body_without_content_length():
    captured = []
    async def app(scope, receive, send):
        while True:
            message = await receive()
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = RequestSizeLimitMiddleware(app, max_body_bytes=8)
    scope = {"type": "http", "method": "POST", "path": "/api/test", "headers": []}
    chunks = iter([
        {"type": "http.request", "body": b"1234", "more_body": True},
        {"type": "http.request", "body": b"56789", "more_body": False},
    ])
    async def receive():
        return next(chunks)
    async def send(message):
        captured.append(message)
    asyncio.run(middleware(scope, receive, send))
    assert captured[0]["status"] == 413


def test_request_size_middleware_rejects_malformed_content_length():
    captured = []
    async def app(scope, receive, send):
        raise AssertionError("downstream app must not be called")
    middleware = RequestSizeLimitMiddleware(app, max_body_bytes=8)
    scope = {"type": "http", "method": "POST", "path": "/api/test",
             "headers": [(b"content-length", b"not-a-number")]}
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}
    async def send(message):
        captured.append(message)
    asyncio.run(middleware(scope, receive, send))
    assert captured[0]["status"] == 400
