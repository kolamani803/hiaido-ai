import asyncio
import statistics
import sys
import time
import unittest
from pathlib import Path
from secrets import token_hex

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops.api.config import Environment, Settings  # noqa: E402
from enterprise_ai_ops.api.main import create_app  # noqa: E402


class PerformanceBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_health_readiness_latency_budget_under_bounded_concurrency(self) -> None:
        secret = token_hex(32)
        settings = Settings(
            environment=Environment.TEST,
            database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
            jwt_secret_key=secret,
            tenant_context_key=secret,
        )
        app = create_app(settings, ready_check=self._ready)
        transport = httpx.ASGITransport(app=app)
        durations: list[float] = []

        async def request(client: httpx.AsyncClient) -> int:
            started = time.perf_counter()
            response = await client.get("/health/ready")
            durations.append((time.perf_counter() - started) * 1000)
            return response.status_code

        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            statuses = await asyncio.gather(*(request(client) for _ in range(100)))

        durations.sort()
        p95 = statistics.quantiles(durations, n=20)[18]
        self.assertTrue(all(status == 200 for status in statuses))
        self.assertLess(p95, 1000, f"health p95 exceeded local budget: {p95:.2f}ms")

    async def _ready(self) -> None:
        await asyncio.sleep(0.01)


if __name__ == "__main__":
    unittest.main()
