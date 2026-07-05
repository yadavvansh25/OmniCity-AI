"""
OmniCity AI — City Copilot RAG Route.

POST /api/copilot
  Accepts natural-language admin queries, performs RAG over city knowledge base,
  returns cited answers via Gemini.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.schemas.models import CopilotQuery, CopilotResponse
from backend.services.ai_service import AIService, get_ai_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/copilot", tags=["copilot"])


@router.post(
    "",
    response_model=CopilotResponse,
    status_code=status.HTTP_200_OK,
    summary="City Copilot — RAG-powered admin Q&A",
    description=(
        "Accepts a natural-language query from a city administrator. "
        "Retrieves relevant context from the city knowledge base (by-laws, "
        "contractor records, incident protocols) and generates a cited, "
        "factual answer via Gemini."
    ),
)
async def query_copilot(
    query: CopilotQuery,
    ai_service: Annotated[AIService, Depends(get_ai_service)],
) -> CopilotResponse:
    logger.info("Copilot query — len=%d zone=%s", len(query.query), query.context_zone)
    try:
        result = await ai_service.copilot_query(query.query, query.context_zone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    logger.info("Copilot response — confidence=%.2f citations=%d", result.confidence, len(result.citations))
    return result
