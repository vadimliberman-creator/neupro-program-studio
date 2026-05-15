"""NeuPro Program Studio — FastAPI backend entrypoint."""
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("neupro")

app = FastAPI(
    title="NeuPro Program Studio",
    description="Edge-AI / NPU deployment lab + R&D program cockpit",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # demo app, single-user
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    """Attach a short correlation id to every request for traceable logs."""
    cid = uuid.uuid4().hex[:8]
    request.state.correlation_id = cid
    response = await call_next(request)
    response.headers["X-Correlation-Id"] = cid
    return response


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "neupro-program-studio",
        "anthropic_key_configured": settings.has_anthropic_key,
    }


# --- Routers (added per phase) ---------------------------------------------
from pipeline.api import router as pipeline_router  # noqa: E402

app.include_router(pipeline_router, prefix="/api/pipeline", tags=["pipeline"])

try:
    from cockpit.api import router as cockpit_router  # noqa: E402

    app.include_router(cockpit_router, prefix="/api/cockpit", tags=["cockpit"])
except ImportError:
    logger.info("cockpit router not available yet")

try:
    from ai.api import router as ai_router  # noqa: E402

    app.include_router(ai_router, prefix="/api/ai", tags=["ai"])
except ImportError:
    logger.info("ai router not available yet")

try:
    from reports.api import router as reports_router  # noqa: E402

    app.include_router(reports_router, prefix="/api/reports", tags=["reports"])
except ImportError:
    logger.info("reports router not available yet")


@app.on_event("startup")
def on_startup():
    logger.info("NeuPro Program Studio backend starting")
    try:
        from database import init_db
        from seed_loader import seed_if_empty

        init_db()
        seed_if_empty()
    except ImportError:
        logger.info("database / seed layer not available yet")
