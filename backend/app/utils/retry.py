import asyncio
import functools
import logging
import random
import time

log = logging.getLogger(__name__)


def async_retry(attempts: int = 3, base_delay: float = 0.5, exceptions: tuple = (Exception,)):
    """Retry an async function with exponential backoff + jitter."""

    def deco(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            for i in range(attempts):
                try:
                    return await fn(*args, **kwargs)
                except exceptions as e:
                    if i == attempts - 1:
                        raise
                    delay = base_delay * (2**i) + random.uniform(0, base_delay / 2)
                    log.warning("%s failed (%s); retry %d/%d in %.1fs", fn.__name__, e, i + 1, attempts - 1, delay)
                    await asyncio.sleep(delay)

        return wrapper

    return deco


def sync_retry(attempts: int = 3, base_delay: float = 0.5, exceptions: tuple = (Exception,)):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            for i in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except exceptions as e:
                    if i == attempts - 1:
                        raise
                    delay = base_delay * (2**i) + random.uniform(0, base_delay / 2)
                    log.warning("%s failed (%s); retry %d/%d in %.1fs", fn.__name__, e, i + 1, attempts - 1, delay)
                    time.sleep(delay)

        return wrapper

    return deco
