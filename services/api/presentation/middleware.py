from __future__ import annotations
import time
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, limit: int = 100, window: int = 60) -> None:
        super().__init__(app)
        self.limit = limit
        self.window = window
        self.buckets: dict[str, tuple[float, float]] = {}  # IP -> (tokens, last_update)

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()

        if client_ip not in self.buckets:
            self.buckets[client_ip] = (float(self.limit), now)

        tokens, last_update = self.buckets[client_ip]

        # Calculate time elapsed and refill tokens
        elapsed = now - last_update
        refill_rate = self.limit / self.window  # tokens per second
        tokens = min(float(self.limit), tokens + (elapsed * refill_rate))
        last_update = now

        if tokens >= 1.0:
            tokens -= 1.0
            self.buckets[client_ip] = (tokens, last_update)
            return await call_next(request)
        else:
            self.buckets[client_ip] = (tokens, last_update)
            wait_time = max(1.0, (1.0 - tokens) / refill_rate)
            return JSONResponse(
                status_code=429,
                content={
                    "data": None,
                    "meta": {},
                    "errors": [
                        {
                            "code": "RATE_LIMIT_EXCEEDED",
                            "message": "Rate limit exceeded. Too many requests.",
                        }
                    ],
                },
                headers={"Retry-After": str(int(wait_time))},
            )
