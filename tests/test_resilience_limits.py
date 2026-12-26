import asyncio
import sys
import unittest
from pathlib import Path
from secrets import token_hex

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops.api.config import Environment, Settings  # noqa: E402
from enterprise_ai_ops.api.main import create_app  # noqa: E402


class ResilienceLimitTests(unittest.IsolatedAsyncioTestCase):
    def _settings(self) -> Settings:
        secret = token_hex(32)
        return Settings(
            environment=Environment.TEST,
            database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
            jwt_secret_key=secret,
            tenant_context_key=secret,
        )

    async def test_request_payload_limit_rejects_before_authentication(self) -> None:
        app = create_app(self._settings(), ready_check=self._ready)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/actions",
                content=b"x" * (64 * 1024 + 1),
            )

        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["code"], "request_too_large")
        self.assertIn("X-Correlation-Id", response.headers)

    async def test_chunked_request_payload_limit_is_enforced(self) -> None:
        app = create_app(self._settings(), ready_check=self._ready)

        async def chunks():
            yield b"x" * 40_000
            yield b"x" * 40_000

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/api/v1/actions", content=chunks())

        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["code"], "request_too_large")

    async def test_concurrent_requests_are_bounded_with_retry_after(self) -> None:
        app = create_app(self._settings(), ready_check=self._slow_ready)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(*(client.get("/health/ready") for _ in range(18)))

        statuses = [response.status_code for response in responses]
        self.assertIn(503, statuses)
        limited = next(response for response in responses if response.status_code == 503)
        self.assertEqual(limited.headers["Retry-After"], "1")

    async def test_slow_uploads_consume_concurrency_slots(self) -> None:
        app = create_app(self._settings(), ready_check=self._ready)
        transport = httpx.ASGITransport(app=app)

        async def slow_chunks():
            yield b"x"
            await asyncio.sleep(1.2)
            yield b"x"

        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(
                *(client.post("/api/v1/actions", content=slow_chunks()) for _ in range(18))
            )

        statuses = [response.status_code for response in responses]
        self.assertGreaterEqual(statuses.count(503), 2)
        self.assertTrue(all(status in {401, 503} for status in statuses))

    async def _ready(self) -> None:
        return None

    async def _slow_ready(self) -> None:
        await asyncio.sleep(1.2)
