import asyncio
import math
import time
from collections import deque

from fastapi import Request

from app.common.errors import RateLimitExceededError
from app.core.config import settings


class SlidingWindowRateLimiter:
    """In-memory async-safe sliding-window rate limiter keyed by client identifier."""

    _MAX_BUCKETS_BEFORE_PRUNE = 10_000

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    def _prune_stale_buckets(self, cutoff: float) -> None:
        stale_keys: list[str] = []
        for k, b in self._buckets.items():
            while b and b[0] <= cutoff:
                b.popleft()
            if not b:
                stale_keys.append(k)
        for k in stale_keys:
            del self._buckets[k]

    async def check(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        async with self._lock:
            if len(self._buckets) >= self._MAX_BUCKETS_BEFORE_PRUNE:
                self._prune_stale_buckets(cutoff)
            bucket = self._buckets.get(key)
            if bucket is not None:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    del self._buckets[key]
                    bucket = None
            if bucket is not None and len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(bucket[0] + self.window_seconds - now))
                return False, retry_after
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        self._buckets.clear()


auth_rate_limiter = SlidingWindowRateLimiter(
    max_requests=settings.AUTH_RATE_LIMIT_REQUESTS,
    window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
)


def _extract_client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            ips = [part.strip() for part in forwarded.split(",") if part.strip()]
            if ips:
                # Rightmost entry is appended by the trusted edge proxy.
                return ips[-1]
    return request.client.host if request.client else "unknown"


async def enforce_auth_rate_limit(request: Request) -> None:
    if not settings.RATE_LIMIT_ENABLED:
        return
    client_ip = _extract_client_ip(request)
    key = f"{request.url.path}:{client_ip}"
    allowed, retry_after = await auth_rate_limiter.check(key)
    if not allowed:
        raise RateLimitExceededError(
            "Too many requests. Please try again later.",
            details={"retry_after_seconds": retry_after},
            headers={"Retry-After": str(retry_after)},
        )
