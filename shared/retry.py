from __future__ import annotations
import asyncio
import functools
from typing import Any, Callable, TypeVar, cast
import asyncpg
import httpx
from shared.logging import get_logger

logger = get_logger("shared.retry")

F = TypeVar("F", bound=Callable[..., Any])


def async_retry(max_attempts: int = 3, base_delay: float = 0.5) -> Callable[[F], F]:
    """Decorator to retry asynchronous functions with exponential backoff on connection errors."""
    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            attempt = 0
            delay = base_delay
            while True:
                try:
                    return await func(*args, **kwargs)
                except (
                    ConnectionError,
                    asyncpg.PostgresConnectionError,
                    httpx.ConnectError
                ) as exc:
                    attempt += 1
                    if attempt >= max_attempts:
                        logger.error(
                            "retry.failed_all_attempts",
                            func=func.__name__,
                            attempt=attempt,
                            error=str(exc)
                        )
                        raise exc
                    logger.warning(
                        "retry.failed_attempt",
                        func=func.__name__,
                        attempt=attempt,
                        next_delay=delay,
                        error=str(exc)
                    )
                    await asyncio.sleep(delay)
                    delay *= 2.0
        return cast(F, wrapper)
    return decorator
