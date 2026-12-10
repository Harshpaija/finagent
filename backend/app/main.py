import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analytics, auth, chat, conversations, documents, evaluations
from app.core.config import settings
from app.core.rate_limit import RateLimitMiddleware, SecurityHeadersMiddleware
from app.database.session import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("finagent")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()  # use `alembic upgrade head` for managed migrations; this is a safe fallback
    try:
        from app.rag import qdrant_store

        qdrant_store.ensure_collection()
    except Exception as e:  # noqa: BLE001 - app must still start if Qdrant is temporarily down
        log.warning("Qdrant not reachable at startup (%s); will retry lazily", e)
    yield


app = FastAPI(title="FinAgent API", version="1.0.0", description="Stateful multi-agent financial document intelligence", lifespan=lifespan)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, documents, conversations, chat, evaluations, analytics):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}
