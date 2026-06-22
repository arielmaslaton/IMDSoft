import json
import os
from typing import Optional

import anthropic
from pydantic import ValidationError

from .prompts import EXTRACTION_PROMPT_V1, RETRY_PROMPT_V1, SYSTEM_PROMPT_V1
from .schemas import SOAPNote

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 2048


def _call_llm(client: anthropic.Anthropic, system: str, messages: list[dict]) -> str:
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=messages,
    )
    return response.content[0].text


def _parse_soap(raw_json: str) -> SOAPNote:
    """Parse and validate LLM output against the SOAP schema."""
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON decode error: {e}") from e
    try:
        return SOAPNote(**data)
    except ValidationError as e:
        raise ValueError(f"Schema validation error: {e}") from e


def structure_note(
    raw_note: str,
    api_key: Optional[str] = None,
) -> SOAPNote:
    """
    Main pipeline: takes a raw clinical note string, returns a validated SOAPNote.
    Retries once on parse failure before raising.
    """
    client = anthropic.Anthropic(api_key=api_key or os.environ["ANTHROPIC_API_KEY"])

    user_message = EXTRACTION_PROMPT_V1.format(raw_note=raw_note)
    messages = [{"role": "user", "content": user_message}]

    raw_output = _call_llm(client, SYSTEM_PROMPT_V1, messages)

    try:
        return _parse_soap(raw_output)
    except ValueError as first_error:
        # One retry: send the error back to the model
        messages.append({"role": "assistant", "content": raw_output})
        messages.append({
            "role": "user",
            "content": RETRY_PROMPT_V1.format(error=str(first_error), raw_note=raw_note),
        })
        retry_output = _call_llm(client, SYSTEM_PROMPT_V1, messages)
        return _parse_soap(retry_output)


def format_soap_text(note: SOAPNote) -> str:
    """Render a SOAPNote as human-readable plain text for display."""
    lines = []

    if note.patient_identifier:
        lines.append(f"Patient: {note.patient_identifier}")
    if note.timestamp:
        lines.append(f"Time:    {note.timestamp}")
    if note.clinician_type:
        lines.append(f"By:      {note.clinician_type}")
    lines.append("")

    lines.append("SUBJECTIVE")
    lines.append(f"  Chief complaint:   {note.subjective.chief_complaint}")
    lines.append(f"  Symptoms:          {note.subjective.symptom_description}")
    if note.subjective.pain_score:
        lines.append(f"  Pain score:        {note.subjective.pain_score}")
    if note.subjective.patient_reported_changes:
        lines.append(f"  Reported changes:  {note.subjective.patient_reported_changes}")
    lines.append("")

    lines.append("OBJECTIVE")
    if note.objective.vital_signs:
        vitals = "  |  ".join(f"{k}: {v}" for k, v in note.objective.vital_signs.items())
        lines.append(f"  Vitals:  {vitals}")
    lines.append(f"  Exam:    {note.objective.physical_exam_findings}")
    if note.objective.relevant_labs:
        labs = ", ".join(f"{k}: {v}" for k, v in note.objective.relevant_labs.items())
        lines.append(f"  Labs:    {labs}")
    if note.objective.device_readings:
        devices = ", ".join(f"{k}: {v}" for k, v in note.objective.device_readings.items())
        lines.append(f"  Devices: {devices}")
    lines.append("")

    lines.append("ASSESSMENT")
    lines.append(f"  Problem:    {note.assessment.primary_diagnosis_or_problem}")
    lines.append(f"  Impression: {note.assessment.clinical_impression}")
    lines.append(f"  Acuity:     {note.assessment.acuity.upper()}")
    if note.assessment.secondary_concerns:
        for concern in note.assessment.secondary_concerns:
            lines.append(f"  - {concern}")
    lines.append("")

    lines.append("PLAN")
    for action in note.plan.immediate_actions:
        lines.append(f"  [ACTION]   {action}")
    for item in note.plan.monitoring:
        lines.append(f"  [MONITOR]  {item}")
    if note.plan.medications:
        for med in note.plan.medications:
            lines.append(f"  [MED]      {med}")
    if note.plan.consults:
        for consult in note.plan.consults:
            lines.append(f"  [CONSULT]  {consult}")
    if note.plan.follow_up:
        lines.append(f"  [FOLLOW-UP] {note.plan.follow_up}")
    lines.append("")

    if note.confidence_flags:
        lines.append(f"⚠ LOW CONFIDENCE: {', '.join(note.confidence_flags)}")

    return "\n".join(lines)
