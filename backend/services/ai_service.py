"""
OmniCity AI — Core AI Service.

Handles all interactions with the Gemini API:
  1. analyse_report()    — multimodal incident ingestion (text + optional image)
  2. copilot_query()     — RAG-style Q&A over city knowledge base
  3. generate_workflow() — automated SMS alert + work-order generation

Falls back to rich mock data when GEMINI_API_KEY is absent (test / CI mode).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from backend.schemas.models import (
    Citation,
    CopilotResponse,
    IncidentCategory,
    IncidentResponse,
    SeverityLevel,
    SMSAlert,
    WorkOrder,
    WorkflowResponse,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory "City Knowledge Base" for RAG
# Simulates indexed PDFs: by-laws, contractor registry, incident protocols
# ---------------------------------------------------------------------------

KNOWLEDGE_BASE: List[Dict[str, str]] = [
    {
        "source": "City By-Laws 2024 — Section 12: Drainage & Waterways",
        "content": (
            "Sector-4 drainage infrastructure is maintained under Contract DRN-2024-047 "
            "awarded to Jal Nirman Contractors Pvt. Ltd. The designated supervisor is "
            "Mr. Ramesh Verma (contact: +91-98001-23456). Last inspection was conducted "
            "on 14 March 2024 with a compliance rating of 78/100. Next scheduled "
            "inspection: 15 September 2024. Known issues: inlet grating blockage at "
            "Zone D-4, requiring quarterly clearance."
        ),
    },
    {
        "source": "Emergency Response Protocol ERP-2024 — Flood & Waterlogging",
        "content": (
            "When waterlogging depth exceeds 30cm in any residential sector, "
            "Response Team FLOOD-ALPHA must be dispatched within 60 minutes. "
            "Primary resources: 4 submersible pumps (depot: Municipal Yard, Sector-9), "
            "sand-bag supply (5000 units pre-positioned). Citizens in low-lying Sectors "
            "4, 7, and 11 must receive SMS advisory via system NAGRIK-ALERT. "
            "Emergency Helpline: 1800-CITY-911."
        ),
    },
    {
        "source": "Contractor Registry 2024 — Infrastructure & Roads",
        "content": (
            "Sector-7 road maintenance: BuildRight Infrastructure Ltd. "
            "Contract RD-2024-032. Supervisor: Ms. Priya Singh (+91-97890-34567). "
            "Sector-11 electrical grid: PowerGrid Solutions. Contract EL-2024-019. "
            "Traffic signal maintenance across all sectors: SignalTech Corp. "
            "Contract TR-2024-008. Last audit: May 2024."
        ),
    },
    {
        "source": "Predictive Analytics Model — Historical Incident Patterns",
        "content": (
            "Historical data (2020–2024) shows 73% of flood events in Sectors 4, 7 "
            "correlate with >40mm rainfall in 3-hour windows. Monsoon risk window: "
            "June 15 – September 30. Sensor threshold for pre-alert: rain gauge "
            ">15mm/hr sustained for 45 minutes. The July 2023 waterlogging crisis in "
            "Sector-7 resulted in 340 citizen complaints, 12-hour response delay, and "
            "estimated economic loss of ₹2.3 Cr. Recommended pre-positioning of pumps "
            "when risk score exceeds 75/100."
        ),
    },
    {
        "source": "Citizen Services Handbook — Waste Management",
        "content": (
            "Solid waste collection schedule: Sectors 1-5 on Monday/Thursday, "
            "Sectors 6-10 on Tuesday/Friday, Sectors 11-15 on Wednesday/Saturday. "
            "Bulk waste disposal contractor: CleanCity Services. "
            "Illegal dumping hotline: 1800-CLEAN-99. "
            "Last waste audit showed Sector-3 compliance at 91%, Sector-8 at 64% "
            "(improvement plan initiated June 2024)."
        ),
    },
    {
        "source": "Traffic Management SOP — Gridlock Response Protocol",
        "content": (
            "Traffic gridlock threshold: >45-minute delays on arterial roads. "
            "Response: Deploy 3 traffic personnel to primary intersections within 20 mins. "
            "Sector-2 main intersection historically peaks between 08:00–10:00 and 17:30–19:30. "
            "Signal optimization through SCOOT system managed by SignalTech Corp. "
            "Emergency vehicle corridor: Route EVC-7 must remain clear during crisis."
        ),
    },
    {
        "source": "Infrastructure Inspection Report — Q1 2024",
        "content": (
            "Critical findings: Sector-6 bridge (BRG-601) shows stress fractures; "
            "load limit reduced to 5 tonnes pending repair (expected: August 2024). "
            "Sector-4 drainage pipe (DRN-407) has 40% capacity reduction due to silt; "
            "desilting scheduled July 2024. Sector-9 water tower requires valve "
            "replacement (PW-901). All findings reported to PWD on 28 February 2024."
        ),
    },
]


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

INGEST_SYSTEM_PROMPT = """You are an AI analyst for OmniCity AI, an urban decision intelligence platform. 
A citizen or sensor has submitted an incident report. Analyse it and return ONLY a valid JSON object.

Classify the incident and respond with EXACTLY this JSON structure (no markdown, no explanation):
{
  "severity": "<low|medium|high|critical>",
  "severity_score": <integer 1-5>,
  "category": "<infrastructure|hazard|waste|traffic|flood|fire|other>",
  "zone": "<zone name, use the provided zone or infer from context, default to 'Unknown'>",
  "description": "<2-3 sentence factual summary of the incident>",
  "recommended_action": "<specific, actionable response step>",
  "estimated_responders_needed": <integer>
}

Rules:
- severity_score: 1=minor nuisance, 2=requires attention, 3=moderate impact, 4=serious, 5=life-threatening
- Be specific in recommended_action (e.g. 'Deploy 2 submersible pumps to Sector-7 drainage inlet')
- If image is provided, prioritize visual evidence for severity assessment"""

COPILOT_SYSTEM_PROMPT = """You are City Copilot, an AI assistant for city administrators at OmniCity AI.
You have access to city by-laws, contractor records, emergency protocols, and incident history.

Answer the administrator's question using the provided knowledge base context.
Respond with ONLY a valid JSON object:
{
  "answer": "<comprehensive answer in 2-4 sentences, citing specific facts>",
  "confidence": <float 0.0-1.0 based on how directly the knowledge base answers the query>,
  "follow_up_questions": ["<question 1>", "<question 2>", "<question 3>"]
}

Be specific. Reference names, contract numbers, dates, and figures from the context.
If the context does not contain enough information, say so clearly and give confidence < 0.5."""

WORKFLOW_SYSTEM_PROMPT = """You are an automated workflow generator for OmniCity AI.
A verified city incident requires an automated response. Generate ONLY a valid JSON object:
{
  "sms_message": "<SMS alert for citizens, max 160 chars, include helpline number>",
  "work_order_title": "<concise work order title, max 10 words>",
  "work_order_description": "<detailed 2-3 sentence description of required work>",
  "assigned_department": "<most appropriate department>",
  "priority": "<low|medium|high|critical>",
  "estimated_completion_hours": <float>,
  "materials_needed": ["<item 1>", "<item 2>", "<item 3>"],
  "contact_supervisor": "<relevant supervisor name and number from records or 'PWD Duty Officer: +91-1800-CITY'>",
  "escalation_contacts": ["<contact 1>", "<contact 2>"],
  "protocol_reference": "<relevant protocol or by-law section>",
  "auto_actions_taken": ["<action 1>", "<action 2>"]
}"""


# ---------------------------------------------------------------------------
# AIService
# ---------------------------------------------------------------------------


class AIService:
    """Async Gemini AI service for OmniCity AI platform."""

    MODEL_ID: str = "gemini-2.5-flash"

    def __init__(self) -> None:
        self.api_key = os.getenv("GEMINI_API_KEY")
        if self.api_key:
            self._client = genai.Client(api_key=self.api_key)
            logger.info("OmniCity AIService initialised — model: %s", self.MODEL_ID)
        else:
            self._client = None
            logger.warning("GEMINI_API_KEY missing — AIService running in MOCK mode.")

    # -----------------------------------------------------------------------
    # 1. MULTIMODAL INCIDENT INGESTION
    # -----------------------------------------------------------------------

    async def analyse_report(
        self,
        text: str,
        zone: str = "Unknown",
        image_b64: Optional[str] = None,
        reporter_type: str = "citizen",
    ) -> IncidentResponse:
        """Analyse a citizen/sensor report via Gemini and return structured incident data."""

        incident_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
        timestamp = datetime.now(timezone.utc).isoformat()

        if not self._client:
            return self._mock_incident(incident_id, text, zone, timestamp)

        prompt_parts: list = [
            f"Zone: {zone}\nReporter Type: {reporter_type}\nIncident Report: {text}",
        ]

        if image_b64:
            prompt_parts.append(
                types.Part.from_bytes(
                    data=__import__("base64").b64decode(image_b64),
                    mime_type="image/jpeg",
                )
            )

        try:
            response = await self._client.aio.models.generate_content(
                model=self.MODEL_ID,
                contents=prompt_parts,
                config=types.GenerateContentConfig(
                    system_instruction=INGEST_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    temperature=0.2,
                    max_output_tokens=512,
                ),
            )
        except Exception as exc:
            err_str = str(exc)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                logger.warning("Gemini quota exceeded — falling back to mock data.")
                return self._mock_incident(incident_id, text, zone, timestamp)
            logger.exception("Gemini ingest call failed: %s", exc)
            raise RuntimeError(f"Gemini API error: {exc}") from exc

        data = self._parse_json(response.text or "")

        return IncidentResponse(
            incident_id=incident_id,
            severity=SeverityLevel(data.get("severity", "medium")),
            severity_score=int(data.get("severity_score", 3)),
            category=IncidentCategory(data.get("category", "other")),
            zone=data.get("zone", zone) or zone,
            description=str(data.get("description", text[:200])),
            recommended_action=str(data.get("recommended_action", "Dispatch field team for assessment.")),
            estimated_responders_needed=int(data.get("estimated_responders_needed", 2)),
            timestamp=timestamp,
            raw_text=text,
            source=reporter_type,
        )

    # -----------------------------------------------------------------------
    # 2. CITY COPILOT — RAG Q&A
    # -----------------------------------------------------------------------

    async def copilot_query(self, query: str, context_zone: Optional[str] = None) -> CopilotResponse:
        """Answer admin query using RAG over the city knowledge base."""

        # Build context (simple keyword-based retrieval)
        relevant_chunks = self._retrieve_chunks(query, context_zone)
        context_text = "\n\n".join(
            f"[{c['source']}]\n{c['content']}" for c in relevant_chunks
        )

        if not self._client:
            return self._mock_copilot(query, relevant_chunks)

        full_prompt = (
            f"KNOWLEDGE BASE CONTEXT:\n{context_text}\n\n"
            f"ADMINISTRATOR QUERY: {query}"
        )

        try:
            response = await self._client.aio.models.generate_content(
                model=self.MODEL_ID,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=COPILOT_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    temperature=0.3,
                    max_output_tokens=768,
                ),
            )
        except Exception as exc:
            err_str = str(exc)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                logger.warning("Gemini quota exceeded — falling back to mock copilot response.")
                return self._mock_copilot(query, relevant_chunks)
            logger.exception("Gemini copilot call failed: %s", exc)
            raise RuntimeError(f"Gemini API error: {exc}") from exc

        data = self._parse_json(response.text or "")

        citations = [
            Citation(
                source=c["source"],
                excerpt=c["content"][:200] + "...",
                relevance=0.85,
            )
            for c in relevant_chunks[:3]
        ]

        return CopilotResponse(
            answer=str(data.get("answer", "I could not find a specific answer in the city records.")),
            citations=citations,
            confidence=float(data.get("confidence", 0.7)),
            follow_up_questions=list(data.get("follow_up_questions", [])),
        )

    # -----------------------------------------------------------------------
    # 3. WORKFLOW AUTOMATION
    # -----------------------------------------------------------------------

    async def generate_workflow(
        self,
        incident_id: str,
        incident_summary: str,
        zone: str,
        severity: str,
        category: str,
    ) -> WorkflowResponse:
        """Generate SMS alert and work-order for a verified incident."""

        ticket_id = f"WO-{uuid.uuid4().hex[:6].upper()}"

        if not self._client:
            return self._mock_workflow(incident_id, ticket_id, zone, severity)

        prompt = (
            f"Incident ID: {incident_id}\n"
            f"Zone: {zone}\n"
            f"Category: {category}\n"
            f"Severity: {severity}\n"
            f"Summary: {incident_summary}"
        )

        try:
            response = await self._client.aio.models.generate_content(
                model=self.MODEL_ID,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=WORKFLOW_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    temperature=0.4,
                    max_output_tokens=1024,
                ),
            )
        except Exception as exc:
            err_str = str(exc)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                logger.warning("Gemini quota exceeded — falling back to mock workflow.")
                return self._mock_workflow(incident_id, ticket_id, zone, severity)
            logger.exception("Gemini workflow call failed: %s", exc)
            raise RuntimeError(f"Gemini API error: {exc}") from exc

        data = self._parse_json(response.text or "")

        sms_msg = str(data.get("sms_message", f"[OmniCity Alert] Incident in {zone}. Avoid the area. Helpline: 1800-CITY-911"))
        return WorkflowResponse(
            sms_alert=SMSAlert(
                recipient_group=f"Citizens in {zone} and adjacent sectors",
                message=sms_msg,
                character_count=len(sms_msg),
                urgency_level=severity.upper(),
            ),
            work_order=WorkOrder(
                ticket_id=ticket_id,
                title=str(data.get("work_order_title", f"Incident Response — {zone}")),
                priority=str(data.get("priority", severity)),
                assigned_department=str(data.get("assigned_department", "Public Works Department")),
                description=str(data.get("work_order_description", incident_summary)),
                estimated_completion_hours=float(data.get("estimated_completion_hours", 4.0)),
                materials_needed=list(data.get("materials_needed", ["Assessment equipment"])),
                contact_supervisor=str(data.get("contact_supervisor", "PWD Duty Officer: 1800-CITY-911")),
            ),
            escalation_contacts=list(data.get("escalation_contacts", ["City Administrator", "Emergency Services"])),
            protocol_reference=str(data.get("protocol_reference", "ERP-2024")),
            auto_actions_taken=list(data.get("auto_actions_taken", ["Incident logged", "Team notified"])),
        )

    # -----------------------------------------------------------------------
    # Private helpers
    # -----------------------------------------------------------------------

    def _retrieve_chunks(self, query: str, zone: Optional[str] = None) -> List[Dict[str, str]]:
        """Simple keyword-based retrieval from KNOWLEDGE_BASE."""
        query_lower = query.lower()
        scored = []
        for chunk in KNOWLEDGE_BASE:
            score = 0
            content_lower = (chunk["source"] + " " + chunk["content"]).lower()
            for word in query_lower.split():
                if len(word) > 3 and word in content_lower:
                    score += 1
            if zone and zone.lower() in content_lower:
                score += 3
            scored.append((score, chunk))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:4] if _ > 0] or KNOWLEDGE_BASE[:2]

    def _parse_json(self, raw: str) -> Dict[str, Any]:
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("JSON parse failed: %s | raw: %s", exc, raw[:300])
            raise ValueError(f"AI returned invalid JSON: {exc}") from exc

    # -----------------------------------------------------------------------
    # Mock fallbacks
    # -----------------------------------------------------------------------

    def _mock_incident(self, incident_id: str, text: str, zone: str, timestamp: str) -> IncidentResponse:
        return IncidentResponse(
            incident_id=incident_id,
            severity=SeverityLevel.HIGH,
            severity_score=4,
            category=IncidentCategory.FLOOD,
            zone=zone or "Sector-7",
            description="Severe waterlogging reported at the intersection. Water level approximately 35cm. Vehicles are stranded and pedestrian movement is impossible.",
            recommended_action="Deploy 2 submersible pumps immediately. Activate FLOOD-ALPHA response team. Issue citizen advisory for Zone 7.",
            estimated_responders_needed=6,
            timestamp=timestamp,
            raw_text=text,
            source="citizen",
        )

    def _mock_copilot(self, query: str, chunks: List[Dict[str, str]]) -> CopilotResponse:
        return CopilotResponse(
            answer=(
                "Based on city records, the Sector-4 drainage infrastructure is maintained under "
                "Contract DRN-2024-047 by Jal Nirman Contractors Pvt. Ltd. The supervisor is "
                "Mr. Ramesh Verma (+91-98001-23456). The last inspection was conducted on "
                "14 March 2024 with a compliance rating of 78/100."
            ),
            citations=[
                Citation(
                    source=chunks[0]["source"] if chunks else "City By-Laws 2024",
                    excerpt=(chunks[0]["content"][:200] + "...") if chunks else "Contract details on file.",
                    relevance=0.92,
                )
            ],
            confidence=0.91,
            follow_up_questions=[
                "When is the next scheduled drainage inspection for Sector-4?",
                "What are the known issues flagged in the last inspection?",
                "Who is the emergency contact for drainage failures?",
            ],
        )

    def _mock_workflow(self, incident_id: str, ticket_id: str, zone: str, severity: str) -> WorkflowResponse:
        sms = f"[OmniCity ALERT] Severe waterlogging in {zone}. Avoid area. Pumping operations underway. ETA: 2hrs. Helpline: 1800-CITY-911"
        return WorkflowResponse(
            sms_alert=SMSAlert(
                recipient_group=f"Citizens in {zone} and adjacent sectors",
                message=sms,
                character_count=len(sms),
                urgency_level="HIGH",
            ),
            work_order=WorkOrder(
                ticket_id=ticket_id,
                title=f"Emergency Flood Response — {zone}",
                priority="critical",
                assigned_department="Public Works Department — Drainage Division",
                description=f"Deploy emergency pumping equipment to address severe waterlogging in {zone}. Water depth ~35cm blocking arterial road. Coordinate with FLOOD-ALPHA team.",
                estimated_completion_hours=3.5,
                materials_needed=["2× Submersible pumps (5HP)", "Sand bags (200 units)", "Traffic cones (50)", "Reflective barriers"],
                contact_supervisor="Ramesh Verma, Jal Nirman — +91-98001-23456",
            ),
            escalation_contacts=["District Collector Office", "State Disaster Management Authority"],
            protocol_reference="ERP-2024 — Section 4: Flood & Waterlogging Response",
            auto_actions_taken=[
                "Incident logged in city database",
                "FLOOD-ALPHA team notified via automated SMS",
                "Municipal yard dispatch order raised",
                "Traffic diversion route activated on SignalTech SCOOT system",
            ],
        )


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_ai_service: AIService | None = None


def get_ai_service() -> AIService:
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
