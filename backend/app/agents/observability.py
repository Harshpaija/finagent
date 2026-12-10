"""Optional, fail-safe Langfuse tracing. No-ops unless LANGFUSE_* keys are set and the package is installed."""
import hashlib
import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar

from app.core.config import settings

log = logging.getLogger(__name__)
_client = None
_init_done = False
_current_trace: ContextVar = ContextVar("lf_trace", default=None)


def _lf():
    global _client, _init_done
    if not _init_done:
        _init_done = True
        if settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY:
            try:
                from langfuse import Langfuse

                _client = Langfuse(
                    public_key=settings.LANGFUSE_PUBLIC_KEY,
                    secret_key=settings.LANGFUSE_SECRET_KEY,
                    host=settings.LANGFUSE_HOST,
                )
            except Exception as e:  # noqa: BLE001
                log.warning("Langfuse disabled: %s", e)
    return _client


def _redact(text: str) -> str:
    if settings.LANGFUSE_LOG_CONTENT:
        return text[:2000]
    return f"<redacted len={len(text)} sha={hashlib.sha256(text.encode()).hexdigest()[:10]}>"


def start_trace(name: str, user_id: str, query: str, **meta):
    lf = _lf()
    if not lf:
        return None
    try:
        trace = lf.trace(name=name, user_id=user_id, input=_redact(query), metadata=meta)
        _current_trace.set(trace)
        return trace
    except Exception as e:  # noqa: BLE001
        log.debug("trace start failed: %s", e)
        return None


def end_trace(trace, output: str = "", **meta) -> None:
    if not trace:
        return
    try:
        trace.update(output=_redact(output), metadata=meta)
        _lf().flush()
    except Exception as e:  # noqa: BLE001
        log.debug("trace end failed: %s", e)


@contextmanager
def trace_span(name: str, **meta):
    """Records latency + metadata for a pipeline step. Yields a dict the caller can add fields to."""
    info: dict = dict(meta)
    t0 = time.perf_counter()
    span = None
    trace = _current_trace.get()
    if trace:
        try:
            span = trace.span(name=name, metadata=meta)
        except Exception:  # noqa: BLE001
            span = None
    try:
        yield info
    except Exception as e:
        info["error"] = str(e)[:300]
        raise
    finally:
        info["latency_ms"] = int((time.perf_counter() - t0) * 1000)
        if span:
            try:
                span.end(metadata=info, level="ERROR" if "error" in info else "DEFAULT")
            except Exception:  # noqa: BLE001
                pass
