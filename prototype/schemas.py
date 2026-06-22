from pydantic import BaseModel, Field
from typing import Optional


class SubjectiveSection(BaseModel):
    chief_complaint: str = Field(description="Primary reason for current clinical attention")
    symptom_description: str = Field(description="Patient-reported or nurse-observed symptoms")
    pain_score: Optional[str] = Field(default=None, description="Pain score if mentioned (e.g. '7/10')")
    patient_reported_changes: Optional[str] = Field(default=None, description="Any changes the patient or family reported")


class ObjectiveSection(BaseModel):
    vital_signs: dict[str, str] = Field(description="Vitals as key-value pairs, e.g. {'HR': '92 bpm', 'BP': '118/76'}")
    physical_exam_findings: str = Field(description="Clinician-observed findings on exam")
    relevant_labs: Optional[dict[str, str]] = Field(default=None, description="Key lab values as key-value pairs")
    device_readings: Optional[dict[str, str]] = Field(default=None, description="Device/monitor readings if present")


class AssessmentSection(BaseModel):
    primary_diagnosis_or_problem: str = Field(description="Lead clinical problem or diagnosis")
    clinical_impression: str = Field(description="Synthesis of subjective + objective findings")
    acuity: str = Field(description="Stability assessment: stable / guarded / critical")
    secondary_concerns: Optional[list[str]] = Field(default=None, description="Additional active clinical concerns")


class PlanSection(BaseModel):
    immediate_actions: list[str] = Field(description="Actions to take now or already taken")
    monitoring: list[str] = Field(description="What to watch and at what frequency")
    medications: Optional[list[str]] = Field(default=None, description="Medication changes or orders")
    consults: Optional[list[str]] = Field(default=None, description="Specialist consults requested")
    follow_up: Optional[str] = Field(default=None, description="Next scheduled reassessment or handoff note")


class SOAPNote(BaseModel):
    patient_identifier: Optional[str] = Field(default=None, description="De-identified patient ID or bed number if present")
    timestamp: Optional[str] = Field(default=None, description="Date/time of the note if present in source")
    clinician_type: Optional[str] = Field(default=None, description="Nurse, physician, resident, etc. if inferable")

    subjective: SubjectiveSection
    objective: ObjectiveSection
    assessment: AssessmentSection
    plan: PlanSection

    confidence_flags: Optional[list[str]] = Field(
        default=None,
        description="Fields where the model had low confidence or the source was ambiguous"
    )
