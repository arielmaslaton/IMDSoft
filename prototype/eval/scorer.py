"""
Field-level keyword recall scorer.

Scoring philosophy:
- We check that expected keywords appear somewhere in the corresponding SOAP field.
- Keyword matching is case-insensitive and partial (substring).
- This is intentionally lightweight — the goal is regression detection, not semantic similarity.
- A perfect score requires all expected keywords to surface in the right section.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..schemas import SOAPNote


@dataclass
class FieldResult:
    field: str
    expected_keywords: list[str]
    matched: list[str]
    missed: list[str]

    @property
    def recall(self) -> float:
        if not self.expected_keywords:
            return 1.0
        return len(self.matched) / len(self.expected_keywords)


@dataclass
class CaseResult:
    case_id: str
    description: str
    field_results: list[FieldResult] = field(default_factory=list)
    acuity_correct: bool | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def overall_recall(self) -> float:
        if not self.field_results:
            return 0.0
        return sum(r.recall for r in self.field_results) / len(self.field_results)

    @property
    def passed(self) -> bool:
        return self.overall_recall >= 0.75 and (self.acuity_correct is not False)


def _haystack(note: SOAPNote, section: str) -> str:
    """Flatten a SOAP section to a single lowercase string for keyword search."""
    if section == "subjective":
        s = note.subjective
        parts = [s.chief_complaint, s.symptom_description,
                 s.pain_score or "", s.patient_reported_changes or ""]
    elif section == "objective":
        o = note.objective
        vitals = " ".join(f"{k} {v}" for k, v in o.vital_signs.items())
        labs = " ".join(f"{k} {v}" for k, v in (o.relevant_labs or {}).items())
        devices = " ".join(f"{k} {v}" for k, v in (o.device_readings or {}).items())
        parts = [vitals, labs, devices, o.physical_exam_findings]
    elif section == "assessment":
        a = note.assessment
        concerns = " ".join(a.secondary_concerns or [])
        parts = [a.primary_diagnosis_or_problem, a.clinical_impression, a.acuity, concerns]
    elif section == "plan":
        p = note.plan
        parts = (
            p.immediate_actions
            + p.monitoring
            + (p.medications or [])
            + (p.consults or [])
            + ([p.follow_up] if p.follow_up else [])
        )
    else:
        return ""
    return " ".join(str(x) for x in parts).lower()


def _check_keywords(note: SOAPNote, section: str, keywords: list[str]) -> FieldResult:
    haystack = _haystack(note, section)
    matched = [kw for kw in keywords if kw.lower() in haystack]
    missed = [kw for kw in keywords if kw.lower() not in haystack]
    return FieldResult(
        field=section,
        expected_keywords=keywords,
        matched=matched,
        missed=missed,
    )


def score_case(note: SOAPNote, expected: dict[str, Any], case_id: str, description: str) -> CaseResult:
    result = CaseResult(case_id=case_id, description=description)

    # Subjective
    subj_exp = expected.get("subjective", {})
    subj_keywords = (
        subj_exp.get("chief_complaint_keywords", [])
        + subj_exp.get("symptom_description_keywords", [])
        + subj_exp.get("symptom_keywords", [])
        + subj_exp.get("patient_reported_keywords", [])
        + subj_exp.get("patient_reported_changes_keywords", [])
    )
    if subj_keywords:
        result.field_results.append(_check_keywords(note, "subjective", subj_keywords))

    # Objective
    obj_exp = expected.get("objective", {})
    obj_keywords = (
        obj_exp.get("vital_signs_required", [])
        + obj_exp.get("exam_keywords", [])
        + obj_exp.get("labs_required", [])
        + obj_exp.get("device_readings_required", [])
    )
    # Add specific values if present
    for key in ["hr_value", "bp_value", "rr_value", "glucose_value", "ag_value", "lactate_value", "wbc_value"]:
        if key in obj_exp:
            obj_keywords.append(obj_exp[key])
    if obj_keywords:
        result.field_results.append(_check_keywords(note, "objective", obj_keywords))

    # Assessment — acuity checked separately
    assess_exp = expected.get("assessment", {})
    assess_keywords = assess_exp.get("primary_keywords", [])
    if assess_keywords:
        result.field_results.append(_check_keywords(note, "assessment", assess_keywords))
    if "acuity" in assess_exp:
        result.acuity_correct = note.assessment.acuity.lower() == assess_exp["acuity"].lower()

    # Plan
    plan_exp = expected.get("plan", {})
    plan_keywords = (
        plan_exp.get("action_keywords", [])
        + plan_exp.get("monitoring_keywords", [])
        + plan_exp.get("med_keywords", [])
    )
    if plan_keywords:
        result.field_results.append(_check_keywords(note, "plan", plan_keywords))

    return result
