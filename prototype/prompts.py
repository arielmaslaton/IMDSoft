"""
All prompts are centralized here with version tags.
Keeping prompts in one place makes iteration and auditing straightforward.
"""

SYSTEM_PROMPT_V1 = """\
You are a clinical documentation assistant working in an acute care (ICU/hospital) setting.
Your task is to transform unstructured clinical notes — which may be fragmented, abbreviated,
or verbally dictated — into a structured SOAP note in JSON format.

Rules you must follow:
1. Extract only what is present in the source text. Do not invent clinical details.
2. If a field cannot be filled from the source, use null — do not fabricate a plausible value.
3. If you are uncertain about a field (ambiguous language, partial information), set the
   field as best you can AND add the field name to confidence_flags.
4. Vital signs should be extracted as key-value pairs (e.g. {"HR": "88 bpm", "BP": "122/74 mmHg"}).
5. Preserve clinical precision: do not round numbers, paraphrase drug names, or simplify values.
6. The assessment.acuity must be one of: stable, guarded, or critical.
7. Output ONLY valid JSON that matches the schema — no prose, no markdown fences, no commentary.
"""

EXTRACTION_PROMPT_V1 = """\
Transform the following clinical note into a structured SOAP JSON note.

--- CLINICAL NOTE START ---
{raw_note}
--- CLINICAL NOTE END ---

Return a single JSON object conforming exactly to this schema:

{{
  "patient_identifier": string | null,
  "timestamp": string | null,
  "clinician_type": string | null,
  "subjective": {{
    "chief_complaint": string,
    "symptom_description": string,
    "pain_score": string | null,
    "patient_reported_changes": string | null
  }},
  "objective": {{
    "vital_signs": {{ "<key>": "<value>", ... }},
    "physical_exam_findings": string,
    "relevant_labs": {{ "<key>": "<value>", ... }} | null,
    "device_readings": {{ "<key>": "<value>", ... }} | null
  }},
  "assessment": {{
    "primary_diagnosis_or_problem": string,
    "clinical_impression": string,
    "acuity": "stable" | "guarded" | "critical",
    "secondary_concerns": [string, ...] | null
  }},
  "plan": {{
    "immediate_actions": [string, ...],
    "monitoring": [string, ...],
    "medications": [string, ...] | null,
    "consults": [string, ...] | null,
    "follow_up": string | null
  }},
  "confidence_flags": [string, ...] | null
}}
"""

RETRY_PROMPT_V1 = """\
Your previous response could not be parsed as valid JSON. The parse error was:

{error}

Please return only the corrected JSON object — no prose, no markdown fences.
The original clinical note was:

--- CLINICAL NOTE START ---
{raw_note}
--- CLINICAL NOTE END ---
"""
