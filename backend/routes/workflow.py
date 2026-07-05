"""
OmniCity AI — Workflow Automation Route.

POST /api/workflow/execute
  Given a verified incident, generates:
  - SMS citizen alert (drafted by Gemini)
  - Maintenance work-order ticket (drafted by Gemini)
  - Escalation contacts + auto-actions taken
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.schemas.models import WorkflowRequest, WorkflowResponse
from backend.services.ai_service import AIService, get_ai_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workflow", tags=["workflow"])


@router.post(
    "/execute",
    response_model=WorkflowResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute automated response workflow",
    description=(
        "Given a verified incident, uses Gemini to draft a citizen SMS alert "
        "and a maintenance crew work-order ticket. Returns escalation contacts "
        "and a log of auto-actions taken."
    ),
)
async def execute_workflow(
    request: WorkflowRequest,
    ai_service: Annotated[AIService, Depends(get_ai_service)],
) -> WorkflowResponse:
    logger.info(
        "Workflow execute — incident=%s zone=%s severity=%s",
        request.incident_id,
        request.zone,
        request.severity,
    )
    try:
        result = await ai_service.generate_workflow(
            incident_id=request.incident_id,
            incident_summary=request.incident_summary,
            zone=request.zone,
            severity=request.severity.value,
            category=request.category.value,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    logger.info(
        "Workflow generated — ticket=%s sms_chars=%d",
        result.work_order.ticket_id,
        result.sms_alert.character_count,
    )
    return result
