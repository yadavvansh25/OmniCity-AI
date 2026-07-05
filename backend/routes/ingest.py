"""
OmniCity AI — Multimodal Incident Ingestion Route.

POST /api/ingest
  Accepts text + optional base-64 image from citizens or sensors,
  returns AI-structured incident report with severity, category, zone.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.schemas.models import IncidentReport, IncidentResponse
from backend.services.ai_service import AIService, get_ai_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ingest", tags=["ingest"])


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_200_OK,
    summary="Ingest multimodal citizen/sensor report",
    description=(
        "Accepts a natural-language description and optional base-64 image. "
        "Sends to Gemini for multimodal analysis. Returns structured incident "
        "report with severity score (1-5), category tag, zone, and recommended action."
    ),
)
async def ingest_report(
    report: IncidentReport,
    ai_service: Annotated[AIService, Depends(get_ai_service)],
) -> IncidentResponse:
    logger.info(
        "Ingest request — zone=%s reporter=%s text_len=%d has_image=%s",
        report.zone,
        report.reporter_type,
        len(report.text),
        bool(report.image_b64),
    )
    try:
        result = await ai_service.analyse_report(
            text=report.text,
            zone=report.zone or "Unknown",
            image_b64=report.image_b64,
            reporter_type=report.reporter_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    logger.info("Incident analysed — id=%s severity=%s", result.incident_id, result.severity)
    return result
