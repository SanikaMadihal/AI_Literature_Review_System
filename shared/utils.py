from __future__ import annotations
import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Coroutine, TypeVar

T = TypeVar("T")

def run_async(coro: Coroutine[None, None, T]) -> T:
    """Run an async coroutine from a synchronous context.
    
    If there is a running event loop in the current thread (e.g. during test suites run with pytest-asyncio),
    submits the coroutine to be executed in a separate thread containing its own event loop to prevent
    RuntimeError. Otherwise, executes via standard asyncio.run().
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(asyncio.run, coro)
            return future.result()
    else:
        return asyncio.run(coro)
