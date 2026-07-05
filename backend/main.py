"""
OmniCity AI — FastAPI application entry point.

Routes:
  GET  /health                   — Health check
  POST /api/ingest               — Multimodal incident ingestion
  POST /api/copilot              — City Copilot RAG Q&A
  GET  /api/analytics            — Real-time zone risk data
  POST /api/analytics/trigger-crisis — Crisis simulation
  POST /api/analytics/reset-crisis   — Reset simulation
  POST /api/workflow/execute     — Automated response workflow
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routes.analytics import router as analytics_router
from backend.routes.copilot import router as copilot_router
from backend.routes.ingest import router as ingest_router
from backend.routes.workflow import router as workflow_router
from backend.schemas.models import HealthResponse

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    city_name = os.getenv("CITY_NAME", "Nagar City")

    app = FastAPI(
        title="OmniCity AI — Decision Intelligence API",
        description=(
            f"**OmniCity AI** powers real-time urban decision-making for {city_name}. "
            "Combines Gemini multimodal AI, predictive analytics, and workflow automation "
            "to transform fragmented city data into actionable intelligence.\n\n"
            "### Core Capabilities\n"
            "- **Multimodal Ingestion**: Analyse citizen photos + text reports\n"
            "- **City Copilot**: RAG-powered Q&A over city by-laws and records\n"
            "- **Risk Radar**: Real-time zone risk scoring and predictive alerts\n"
            "- **Workflow Automation**: AI-drafted SMS alerts and work orders"
        ),
        version="2.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    raw_origins = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:5500,http://127.0.0.1:5500,"
        "http://localhost:5173,http://127.0.0.1:5173,null",
    )
    allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept"],
    )

    # Routers
    app.include_router(ingest_router)
    app.include_router(copilot_router)
    app.include_router(analytics_router)
    app.include_router(workflow_router)

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["health"],
        summary="Service health check",
    )
    async def health_check() -> HealthResponse:
        return HealthResponse()

    logger.info("OmniCity AI API v2.0.0 initialised — city: %s", city_name)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True, log_level="info")
