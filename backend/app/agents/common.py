import time
from contextlib import asynccontextmanager

from langchain_core.runnables import RunnableConfig


def get_emit(config: RunnableConfig):
    emit = (config or {}).get("configurable", {}).get("emit")

    async def _noop(_event: dict) -> None:
        return None

    return emit or _noop


class Step:
    def __init__(self):
        self.detail = ""


@asynccontextmanager
async def agent_step(emit, agent: str, detail: str = ""):
    """Emits running -> completed/failed status events around an agent node."""
    step = Step()
    step.detail = detail
    await emit({"type": "agent_status", "agent": agent, "status": "running", "detail": detail})
    t0 = time.perf_counter()
    try:
        yield step
    except Exception as e:  # noqa: BLE001
        await emit({"type": "agent_status", "agent": agent, "status": "failed", "detail": str(e)[:200]})
        raise
    await emit(
        {
            "type": "agent_status",
            "agent": agent,
            "status": "completed",
            "detail": step.detail,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
        }
    )


def format_history(history: list[dict], summary: str | None, last_n: int = 6) -> str:
    lines = []
    if summary:
        lines.append(f"Summary of earlier conversation: {summary}")
    for m in history[-last_n:]:
        lines.append(f"{m['role']}: {m['content'][:600]}")
    return "\n".join(lines)
