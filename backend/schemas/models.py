"""
OmniCity AI — Pydantic schemas for all API endpoints.

Models:
  - Ingest:    IncidentReport  →  IncidentResponse
  - Copilot:   CopilotQuery    →  CopilotResponse
  - Analytics: AnalyticsResponse
  - Workflow:  WorkflowRequest →  WorkflowResponse
  - Health:    HealthResponse
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class SeverityLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentCategory(str, Enum):
    INFRASTRUCTURE = "infrastructure"
    HAZARD = "hazard"
    WASTE = "waste"
    TRAFFIC = "traffic"
    FLOOD = "flood"
    FIRE = "fire"
    OTHER = "other"


# ---------------------------------------------------------------------------
# Ingest — multimodal citizen report ingestion
# ---------------------------------------------------------------------------


class IncidentReport(BaseModel):
    """Incoming citizen or sensor report."""

    text: str = Field(
        ...,
        min_length=5,
        max_length=2000,
        description="Natural-language description of the incident.",
    )
    image_b64: Optional[str] = Field(
        default=None,
        description="Base-64 encoded JPEG/PNG image (optional).",
    )
    zone: Optional[str] = Field(
        default=None,
        description="City zone identifier, e.g. 'Sector-7'.",
    )
    reporter_type: str = Field(
        default="citizen",
        description="Source of the report: citizen | sensor | cctv.",
    )

    @field_validator("text")
    @classmethod
    def sanitize_text(cls, v: str) -> str:
        return v.strip()


class IncidentResponse(BaseModel):
    """Structured AI-analysed incident report."""

    incident_id: str
    severity: SeverityLevel
    severity_score: int = Field(..., ge=1, le=5, description="1 (low) – 5 (critical)")
    category: IncidentCategory
    zone: str
    description: str
    recommended_action: str
    estimated_responders_needed: int
    timestamp: str
    raw_text: str
    source: str = "citizen"


# ---------------------------------------------------------------------------
# Copilot — City RAG Q&A
# ---------------------------------------------------------------------------


class CopilotQuery(BaseModel):
    """Incoming natural-language query for the City Copilot."""

    query: str = Field(..., min_length=3, max_length=1000)
    context_zone: Optional[str] = Field(
        default=None,
        description="Optional zone context to narrow RAG retrieval.",
    )

    @field_validator("query")
    @classmethod
    def sanitize_query(cls, v: str) -> str:
        return v.strip()


class Citation(BaseModel):
    """Source reference returned with a copilot answer."""

    source: str
    excerpt: str
    relevance: float = Field(..., ge=0.0, le=1.0)


class CopilotResponse(BaseModel):
    """RAG-augmented answer from City Copilot."""

    answer: str
    citations: List[Citation]
    confidence: float = Field(..., ge=0.0, le=1.0)
    follow_up_questions: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Analytics — simulated sensor + BigQuery stream
# ---------------------------------------------------------------------------


class ZoneRisk(BaseModel):
    """Risk profile for a single city zone."""

    zone_id: str
    zone_name: str
    risk_score: float = Field(..., ge=0.0, le=100.0)
    risk_level: SeverityLevel
    active_incidents: int
    sensor_reading: float
    flood_probability: float = Field(..., ge=0.0, le=1.0)
    traffic_index: float = Field(..., ge=0.0, le=1.0)
    last_updated: str


class TimeSeriesPoint(BaseModel):
    """Single data-point for the risk trend chart."""

    timestamp: str
    avg_risk: float
    incident_count: int
    zone_id: Optional[str] = None


class AnalyticsResponse(BaseModel):
    """Full analytics payload: zone risks + time series."""

    zones: List[ZoneRisk]
    time_series: List[TimeSeriesPoint]
    total_active_incidents: int
    zones_at_critical: int
    avg_response_time_min: float
    incidents_resolved_today: int
    sensor_anomalies_detected: int


# ---------------------------------------------------------------------------
# Crisis trigger — simulated batch data injection
# ---------------------------------------------------------------------------


class CrisisTriggerResponse(BaseModel):
    """Result of triggering a simulated crisis event."""

    crisis_id: str
    zone: str
    reports_injected: int
    incidents_processed: List[IncidentResponse]
    risk_delta: float
    message: str


# ---------------------------------------------------------------------------
# Workflow — automated action generation
# ---------------------------------------------------------------------------


class WorkflowRequest(BaseModel):
    """Request to generate automated response for a verified incident."""

    incident_id: str
    incident_summary: str
    zone: str
    severity: SeverityLevel
    category: IncidentCategory


class SMSAlert(BaseModel):
    """Drafted SMS citizen alert."""

    recipient_group: str
    message: str
    character_count: int
    urgency_level: str


class WorkOrder(BaseModel):
    """Maintenance crew work-order ticket."""

    ticket_id: str
    title: str
    priority: str
    assigned_department: str
    description: str
    estimated_completion_hours: float
    materials_needed: List[str]
    contact_supervisor: str


class WorkflowResponse(BaseModel):
    """AI-generated response workflow for a verified incident."""

    sms_alert: SMSAlert
    work_order: WorkOrder
    escalation_contacts: List[str]
    protocol_reference: str
    auto_actions_taken: List[str]


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """API health check payload."""

    status: str = "ok"
    version: str = "2.0.0"
    platform: str = "OmniCity AI"
    message: str = "Decision Intelligence Platform is operational."
