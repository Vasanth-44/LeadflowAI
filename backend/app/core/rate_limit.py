from collections import defaultdict, deque
import threading
import time

from fastapi import HTTPException, Request, status

from app.core.config import settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP rate limiter for public intake endpoints."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many lead submissions. Please wait a minute and try again.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


intake_rate_limiter = SlidingWindowRateLimiter(
    max_requests=settings.public_rate_limit_per_minute,
    window_seconds=60,
)
auth_rate_limiter = SlidingWindowRateLimiter(
    max_requests=settings.auth_rate_limit_per_minute,
    window_seconds=60,
)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def enforce_intake_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on public intake by client IP."""
    intake_rate_limiter.check(_client_ip(request))


def enforce_auth_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on auth endpoints by client IP."""
    auth_rate_limiter.check(_client_ip(request))
