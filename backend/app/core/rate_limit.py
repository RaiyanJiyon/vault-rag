import math
import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status

from app.core.config import settings
from app.core.security import resolve_client_ip


class RateLimiter:
    """In-memory sliding-window rate limiter dependency for FastAPI routes."""

    def __init__(self, max_requests: int, window_seconds: int, scope: str) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope = scope
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_prune: float = 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    @staticmethod
    def _client_key(request: Request) -> str:
        return resolve_client_ip(request) or "unknown"

    def _prune_stale_buckets(self, cutoff: float, now: float) -> None:
        if now - self._last_prune < self.window_seconds:
            return
        self._last_prune = now
        stale_keys = [key for key, bucket in self._hits.items() if not bucket or bucket[-1] <= cutoff]
        for key in stale_keys:
            del self._hits[key]

    async def __call__(self, request: Request) -> None:
        if settings.app_env == "test" and not getattr(request.app.state, "enforce_rate_limits", False):
            return

        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket_key = f"{self.scope}:{self._client_key(request)}"

        with self._lock:
            self._prune_stale_buckets(cutoff, now)
            bucket = self._hits.setdefault(bucket_key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(self.window_seconds - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )

            bucket.append(now)


login_rate_limiter = RateLimiter(max_requests=10, window_seconds=60, scope="auth_login")
query_rate_limiter = RateLimiter(max_requests=30, window_seconds=60, scope="rag_query")
upload_rate_limiter = RateLimiter(max_requests=20, window_seconds=60, scope="doc_upload")
