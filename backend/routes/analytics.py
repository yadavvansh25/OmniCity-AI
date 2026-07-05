"""
OmniCity AI — Analytics & Crisis Trigger Routes.

GET  /api/analytics       — Returns simulated sensor stream, zone risks, time-series.
POST /api/trigger-crisis  — Injects a batch of crisis reports and processes them.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from backend.schemas.models import (
    AnalyticsResponse,
    CrisisTriggerResponse,
    IncidentCategory,
    IncidentReport,
    IncidentResponse,
    SeverityLevel,
    TimeSeriesPoint,
    ZoneRisk,
)
from backend.services.ai_service import AIService, get_ai_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/analytics", tags=["analytics"])

CITY_NAME = os.getenv("CITY_NAME", "Nagar City")
CRISIS_ZONE = os.getenv("CRISIS_ZONE", "Sector-7")

# ---------------------------------------------------------------------------
# City zone definitions (30 zones for the SVG grid)
# ---------------------------------------------------------------------------

ZONES = [
    {"id": f"Z{i+1:02d}", "name": f"Sector-{i+1}"}
    for i in range(30)
]

# Baseline risk scores (simulate realistic city data)
_BASELINE_RISKS = {
    f"Z{i+1:02d}": round(random.uniform(5, 45), 1)
    for i in range(30)
}

# Crisis state — modified by trigger-crisis endpoint
_CRISIS_STATE: dict = {
    "active": False,
    "zone": None,
    "intensity": 0.0,
    "incidents": [],
}


# ---------------------------------------------------------------------------
# GET /api/analytics
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=AnalyticsResponse,
    summary="Get real-time city analytics",
    description="Returns zone risk scores, sensor readings, and time-series data.",
)
async def get_analytics() -> AnalyticsResponse:
    zones_data: List[ZoneRisk] = []
    now = datetime.now(timezone.utc)
    total_incidents = 0
    critical_zones = 0

    for z in ZONES:
        base = _BASELINE_RISKS.get(z["id"], 20.0)
        jitter = random.uniform(-3, 3)

        # Apply crisis boost if active
        if _CRISIS_STATE["active"] and _CRISIS_STATE["zone"] == z["name"]:
            risk = min(95.0, base + _CRISIS_STATE["intensity"] * random.uniform(40, 60))
        elif _CRISIS_STATE["active"] and random.random() < 0.3:
            risk = min(80.0, base + random.uniform(10, 25))
        else:
            risk = max(2.0, base + jitter)

        risk = round(risk, 1)

        if risk >= 75:
            level = SeverityLevel.CRITICAL
            critical_zones += 1
            inc = random.randint(3, 8)
        elif risk >= 50:
            level = SeverityLevel.HIGH
            inc = random.randint(1, 4)
        elif risk >= 25:
            level = SeverityLevel.MEDIUM
            inc = random.randint(0, 2)
        else:
            level = SeverityLevel.LOW
            inc = 0

        total_incidents += inc

        zones_data.append(ZoneRisk(
            zone_id=z["id"],
            zone_name=z["name"],
            risk_score=risk,
            risk_level=level,
            active_incidents=inc,
            sensor_reading=round(random.uniform(10, 80) + (risk * 0.5), 1),
            flood_probability=round(min(1.0, risk / 100 * random.uniform(0.8, 1.2)), 3),
            traffic_index=round(random.uniform(0.2, 0.9), 2),
            last_updated=now.isoformat(),
        ))

    # Time-series — last 24 data points (each = 30 min interval)
    time_series: List[TimeSeriesPoint] = []
    for i in range(24, 0, -1):
        ts = now - timedelta(minutes=30 * i)
        base_risk = 20.0
        if _CRISIS_STATE["active"] and i < 8:
            # Crisis spike in last 4 hours
            spike = _CRISIS_STATE["intensity"] * max(0, (8 - i)) * 6
            avg = min(85, base_risk + spike + random.uniform(-2, 4))
        else:
            avg = base_risk + random.uniform(-5, 8)
        time_series.append(TimeSeriesPoint(
            timestamp=ts.isoformat(),
            avg_risk=round(max(0, avg), 1),
            incident_count=random.randint(0, 5 if not _CRISIS_STATE["active"] else 20),
        ))

    return AnalyticsResponse(
        zones=zones_data,
        time_series=time_series,
        total_active_incidents=total_incidents,
        zones_at_critical=critical_zones,
        avg_response_time_min=round(random.uniform(12, 35), 1),
        incidents_resolved_today=random.randint(8, 24),
        sensor_anomalies_detected=random.randint(0, 6) + (10 if _CRISIS_STATE["active"] else 0),
    )


# ---------------------------------------------------------------------------
# POST /api/trigger-crisis
# ---------------------------------------------------------------------------

CRISIS_REPORTS = [
    "Water logging on main road, vehicles stuck, please help urgently!",
    "Severe flooding at the market area, shops submerged, people evacuating.",
    "Road completely flooded, cannot see the road at all, 2 feet of water.",
    "My street is flooded, elderly residents need help, ambulance cannot reach.",
    "Drainage overflow near school, children stranded, need immediate pump.",
    "Manhole covers have come off due to flooding, very dangerous situation.",
    "Basement parking lot fully flooded, 5 cars trapped, need pump urgently.",
    "Flooding near hospital entrance, patients being diverted, critical situation.",
    "Bridge approach road flooded, complete traffic standstill, please divert.",
    "Waterlogging near electric transformer, sparks observed, dangerous!",
    "Elderly woman collapsed in waterlogged area, ambulance cannot pass.",
    "Municipal drains overflowing for past 2 hours, situation worsening.",
    "Street lights are submerged, total darkness after flood waters rose.",
    "Flood water entering residential homes, ground floor units evacuated.",
    "Water supply lines contaminated due to flooding, people drinking dirty water.",
    "Trees have fallen into flood water, blocking drainage and road access.",
    "Playground and community center completely submerged, children displaced.",
    "Grocery store flooded, food contaminated, residents have no supplies.",
    "Mobile phone signals lost in affected area, people cannot call for help.",
    "District hospital backup generator failing due to flooding, critical.",
]


@router.post(
    "/trigger-crisis",
    response_model=CrisisTriggerResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger simulated crisis event",
    description="Injects 20 crisis citizen reports for demo purposes. Activates Risk Radar.",
)
async def trigger_crisis(
    ai_service: Annotated[AIService, Depends(get_ai_service)],
) -> CrisisTriggerResponse:
    global _CRISIS_STATE

    crisis_id = f"CRISIS-{uuid.uuid4().hex[:6].upper()}"
    zone = CRISIS_ZONE

    logger.info("🚨 Crisis triggered — id=%s zone=%s", crisis_id, zone)

    # Process first 5 reports through Gemini (fast demo), rest as mocks
    processed: List[IncidentResponse] = []

    tasks = []
    for i, report_text in enumerate(CRISIS_REPORTS[:5]):
        tasks.append(
            ai_service.analyse_report(
                text=report_text,
                zone=zone,
                reporter_type="citizen",
            )
        )

    results = await asyncio.gather(*tasks, return_exceptions=True)
    for r in results:
        if isinstance(r, IncidentResponse):
            processed.append(r)

    # Generate the remaining 15 as structured mocks
    now = datetime.now(timezone.utc)
    for i, report_text in enumerate(CRISIS_REPORTS[5:]):
        processed.append(IncidentResponse(
            incident_id=f"INC-{uuid.uuid4().hex[:8].upper()}",
            severity=SeverityLevel.HIGH if i % 3 != 0 else SeverityLevel.CRITICAL,
            severity_score=4 if i % 3 != 0 else 5,
            category=IncidentCategory.FLOOD,
            zone=zone,
            description=report_text,
            recommended_action="Deploy emergency response team. Activate FLOOD-ALPHA protocol.",
            estimated_responders_needed=4,
            timestamp=(now - timedelta(minutes=i * 2)).isoformat(),
            raw_text=report_text,
            source="citizen",
        ))

    # Activate crisis state
    _CRISIS_STATE = {
        "active": True,
        "zone": zone,
        "intensity": 1.0,
        "incidents": processed,
    }

    prev_risk = _BASELINE_RISKS.get("Z07", 25.0)
    _BASELINE_RISKS["Z07"] = 88.0

    return CrisisTriggerResponse(
        crisis_id=crisis_id,
        zone=zone,
        reports_injected=20,
        incidents_processed=processed,
        risk_delta=round(88.0 - prev_risk, 1),
        message=f"Crisis simulation activated for {zone}. 20 reports processed. Risk Radar updated.",
    )


@router.post(
    "/reset-crisis",
    status_code=status.HTTP_200_OK,
    summary="Reset crisis simulation",
)
async def reset_crisis() -> dict:
    global _CRISIS_STATE
    _CRISIS_STATE = {"active": False, "zone": None, "intensity": 0.0, "incidents": []}
    _BASELINE_RISKS.update({
        f"Z{i+1:02d}": round(random.uniform(5, 45), 1)
        for i in range(30)
    })
    return {"status": "reset", "message": "Crisis simulation cleared."}
