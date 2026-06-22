# Clinical Documentation Structuring Engine — Design Document

## 1. Problem Statement

Clinical documentation in acute care is fractured across at least four channels: free-text nurse notes, physician verbal rounds, device telemetry, and lab result feeds. The same patient event is described differently by the nurse at 06:00, the resident at 09:00, and the attending at 11:00. When information is exchanged verbally during rounds, it is rarely transcribed in full or accurately — meaning the written record diverges from the mental model actually being used to care for the patient.

The specific problem this tool solves: **a clinician who reads a patient's notes cannot reliably reconstruct the patient's current state from the documentation alone**. Key information is buried in prose, omitted entirely, or duplicated inconsistently. This increases handoff risk, slows clinical decision-making, and introduces avoidable documentation burden.

**This prototype addresses the highest-leverage entry point**: transforming unstructured free-text notes and verbal dictations into structured SOAP-format documentation. SOAP (Subjective, Objective, Assessment, Plan) is the universal schema used across acute care disciplines and is directly compatible with existing clinical workflows.

---

## 2. Target Audience

**Primary users:** ICU nurses and ward nurses authoring shift notes and handoff summaries. They produce the highest volume of unstructured documentation and are under the greatest time pressure.

**Secondary users:** Physicians and residents who receive structured summaries during rounds or handoffs and who may also use the tool to structure their own dictated notes.

**Indirect beneficiaries:** Charge nurses, care coordinators, and clinical informaticists who consume aggregated patient data for bed management and quality review.

This tool is deliberately not designed for patients or families — clinical precision and completeness take priority over readability for non-clinicians.

---

## 3. Solution: Functionality and Architecture

### 3.1 Core Mechanic

A raw clinical note (nurse note, verbal dictation, physician progress note) is submitted as plain text. The system uses a large language model to extract and classify information into a validated SOAP schema. The output is a structured JSON object that can be rendered as a formatted note, stored in an EHR, or consumed downstream.

```
Raw text input
     │
     ▼
┌─────────────────────────────────┐
│  Extraction Prompt (v1)         │
│  + System Prompt                │
│  + Raw Note                     │
└────────────────┬────────────────┘
                 │
                 ▼
          Claude claude-sonnet-4-6
                 │
                 ▼
┌─────────────────────────────────┐
│  JSON output                    │
│  Pydantic schema validation     │
│  → retry once on parse fail     │
└────────────────┬────────────────┘
                 │
                 ▼
         SOAPNote object
         │              │
         ▼              ▼
  Formatted text   Raw JSON (FHIR-ready)
```

### 3.2 Schema Design

The SOAP schema (`schemas.py`) enforces:
- **Subjective:** chief complaint, symptom description, pain score, patient-reported changes
- **Objective:** vital signs (key-value map), physical exam findings, labs (key-value map), device readings (key-value map)
- **Assessment:** primary diagnosis/problem, clinical impression, acuity (stable/guarded/critical), secondary concerns
- **Plan:** immediate actions, monitoring parameters, medications, consults, follow-up
- **Confidence flags:** fields where the LLM had low confidence or source was ambiguous — surfaces uncertainty rather than hiding it

All fields use `Optional` where clinical absence is legitimate. Null is explicitly preferred over fabrication.

### 3.3 Model Choice: Claude claude-sonnet-4-6

**Why Claude claude-sonnet-4-6:**
- Strong structured output compliance with complex nested schemas — critical for a production pipeline
- Low hallucination rate on extraction tasks: when instructed to return null rather than invent, it does so reliably
- Instruction following for clinical precision rules (do not round numbers, preserve drug names, etc.)
- Cost-effective at scale: ~$3/M input tokens vs. Opus at $15/M, with comparable extraction quality for this task class

**Why not fine-tuning or a smaller model:**
- We have no labeled training data and no time to create it at prototype stage
- Clinical note structure is highly variable; few-shot prompting in-context is more robust than a fine-tuned model on a narrow distribution
- Smaller models (Haiku, GPT-3.5-class) show significantly higher null-omission rates — they fill in plausible values rather than returning null, which is the more dangerous failure mode in a clinical context

**Why not RAG:**
- The patient context needed for structuring is entirely present in the input note itself
- RAG adds latency, complexity, and retrieval failure modes without benefit at this scope
- RAG becomes valuable in v2 when cross-note reasoning is needed (e.g., "has this patient's lactate been trending up across three shifts?")

### 3.4 Prompt Design

Three prompts are maintained in `prompts.py`:

1. **System prompt:** establishes role, extraction-only rules, null-preference over fabrication, confidence flag behavior, output format constraint
2. **Extraction prompt:** schema-anchored extraction with explicit JSON structure included inline — this reduces format deviation compared to relying solely on the system prompt
3. **Retry prompt:** on Pydantic or JSON parse failure, the error is returned to the model with the original note for one correction pass

Prompts are versioned (`_V1` suffix) to support A/B testing and rollback.

---

## 4. Evaluation: Metrics and Success Criteria

### 4.1 Prototype Eval (current)

The eval harness (`prototype/eval/`) runs 8 hand-crafted cases with expected keyword sets per SOAP section. Scoring:
- **Field recall:** fraction of expected keywords present in the corresponding section
- **Acuity accuracy:** exact match on stable/guarded/critical
- **Pass threshold:** ≥75% field recall AND correct acuity
- **Target:** 7/8 cases passing

This is a regression harness, not a benchmark. Its purpose is to catch prompt regressions during iteration, not to report an absolute quality score.

### 4.2 Production Metrics

| Metric | Measurement | Target |
|---|---|---|
| Field completeness rate | % of non-null source fields correctly extracted | ≥90% |
| Null precision | % of null outputs where source was truly absent | ≥95% (no fabrication) |
| Acuity accuracy | Clinician agreement on stable/guarded/critical | ≥85% |
| Parse success rate | % of runs requiring zero or one retry | ≥99% |
| End-to-end latency | Time from note submission to structured output | <8 seconds P95 |
| Clinician override rate | % of fields manually corrected post-generation | <20% |

**Success criteria for production readiness:** all six metrics at target for 30 consecutive days of production use with a minimum of 500 notes processed.

---

## 5. Failure Modes and Mitigations

### 5.1 Hallucination / Fabrication
**Risk:** Model invents a vital sign, lab value, or medication not present in the source note.  
**Severity:** High — could propagate to downstream clinical decisions.  
**Mitigations:**
- System prompt explicitly instructs null over fabrication, with specific field examples
- Confidence flags surface ambiguous extractions for human review
- Clinician review step before any note is committed to the EHR
- Future: output grounding — highlight source spans that support each extracted field

### 5.2 Schema Parse Failure
**Risk:** Model output is not valid JSON or fails Pydantic validation, causing pipeline failure.  
**Mitigations:**
- One automatic retry with the error returned to the model
- After retry failure: graceful degradation — return the raw model output with a parse-failure flag rather than a hard error

### 5.3 Sensitive Information Handling
**Risk:** Clinical notes contain PHI (patient health information). Sending to a third-party API may violate HIPAA.  
**Mitigations:**
- Use Anthropic's HIPAA-eligible Business Associate Agreement (BAA) tier
- De-identification preprocessing before API call (rule-based regex for names, DOBs, MRNs) — prototype does not yet implement this
- Data residency and logging controls configured before any production use

### 5.4 Acuity Misclassification
**Risk:** A critical patient is classified as "stable," leading to insufficient monitoring.  
**Severity:** Highest possible — this is the most dangerous failure mode.  
**Mitigations:**
- Three-class acuity is conservative: when ambiguous, prompt instructs to prefer the higher acuity
- Acuity field is prominently flagged in the formatted output and is the first thing a reviewing clinician sees
- The tool is explicitly framed as a documentation assistant, not a clinical decision support system — acuity is a documentation label, not a triage decision

### 5.5 Outdated or Contradictory Information
**Risk:** If a note references earlier state ("yesterday's WBC was 14, now 9.2"), the model may extract the wrong value.  
**Mitigations:**
- Prompt instructs to extract the most current value and flag if temporal ambiguity is present
- Future: explicit temporal extraction pass with "as of this note" anchoring

---

## 6. Tradeoffs: What Was Not Built and Why

| Capability | Decision | Reason |
|---|---|---|
| EHR / FHIR integration | Not built | Would consume 2-3× the time budget for integration plumbing; the JSON output is FHIR-shaped by design |
| Audio transcription | Not built | Real-time STT (Whisper or deepgram) is a separate system boundary; the input is already text |
| De-identification preprocessing | Not built | Important for production but not the core AI mechanic being evaluated |
| Semantic similarity in eval | Not built | Keyword recall catches the signal we need; semantic embeddings add complexity without proportional value at prototype scale |
| Multi-note synthesis / trending | Not built | Single-note extraction is the foundation; cross-note reasoning is v2 |
| UI | Not built | CLI is sufficient to demonstrate the core mechanic; a web UI adds no evaluation signal |
| Fine-tuned model | Not built | No labeled data exists; in-context extraction with a capable model outperforms a fine-tuned small model at this scale |

---

## 7. Rollout Plan

### 7.1 Days 1–30: Controlled Pilot
**Who:** 3–5 ICU nurses on a single unit, with explicit informed consent and clinical safety briefing.  
**What:** Tool runs in shadow mode — nurses complete documentation as usual, then review the AI-generated SOAP note and rate it (accept / accept with edits / reject).  
**Goal:** Collect 200+ shadow-mode notes with clinician ratings. Identify systematic errors (e.g., consistently missing ventilator settings, wrong acuity for a specific presentation type).  
**Not yet:** No AI output enters the EHR. Zero patient safety exposure.

**Adoption signals to watch:**
- Accept-as-is rate >40% (establishes baseline utility)
- No clinician escalation due to AI output content
- Average review time <2 minutes per note

### 7.2 Days 31–60: Assisted Documentation
**Who:** Expand to 10–15 nurses. Introduce physician residents on the same unit.  
**What:** AI note appears as a draft in the documentation workflow. Clinician edits and signs — their edited version is the record of truth.  
**Goal:** Measure edit distance between AI draft and final signed note. Target: <3 field edits per note on average.  
**Track:** Override rate by field (which fields are most often corrected?) → feeds prompt improvement backlog.

### 7.3 Days 61–90: Measure and Decide
**What:** Full unit rollout with structured quality review. Clinical informatics team reviews a random 5% sample weekly.  
**KPIs for continuation decision:**
- Field completeness ≥90%
- Null precision ≥95%
- Acuity agreement ≥85% with attending physician review
- Clinician-reported time savings ≥15 minutes/shift
- Zero patient safety events attributable to AI output

### 7.4 Trust and Change Management
- **Day 1 framing:** "This generates a draft that you review and own." Never "AI writes your notes." Clinicians must understand they are the author of record.
- **Education:** 30-minute hands-on training session, not a slide deck. Nurses run the tool on past notes during training.
- **Champion network:** Identify 1–2 early-adopter nurses per unit who become internal experts and peer trainers.
- **Feedback channel:** One-click thumbs-down on any field with a free-text reason — feeds directly to the improvement backlog, visible to the nurses who submitted it.
- **Transparency:** Confidence flags are visible to the clinician. The tool shows what it was uncertain about. This builds trust faster than a tool that presents all output with equal confidence.

### 7.5 Kill Criteria
The tool is suspended immediately if any of the following occur:
- A patient safety event is plausibly linked to AI-generated documentation
- Fabrication (hallucinated clinical value) rate exceeds 2% of fields
- Clinician acceptance rate falls below 30% after 60 days of production use
- Regulatory or compliance flag from the legal/compliance team

---

## 8. Forward-Looking Section

### 8.1 If I Had 4 More Weeks

**Priority 1 — De-identification preprocessing.** Before this can touch a production environment, PHI must be stripped before the API call. A rule-based de-identifier (regex + spaCy NER) runs in <100ms and is the single most important blocker to production use.

**Priority 2 — Source grounding / highlighting.** Each extracted field in the structured note is linked back to the source span that justified it. This makes clinician review 3× faster (they check the highlighted span, not re-read the whole note) and is the most effective trust-building feature.

**Priority 3 — Voice input path.** Connect Whisper (or a real-time STT service like Deepgram) as an input adapter. Nurses currently dictate at the bedside — removing the typing step is the highest-leverage UX change. The structuring pipeline is identical; only the input changes.

**Priority 4 — Prompt hardening with real failure cases.** The first 30-day pilot will produce real failure examples. The most impactful use of week 4 is rewriting prompts around the actual failure distribution, not hypothetical ones.

### 8.2 If I Had a Team of 4 and 6 Months: v2 Architecture

By month 6, the single-note extraction tool evolves into a **patient timeline intelligence layer**:

```
Note ingestion (multi-source)
     │
     ├── Free text notes  (v1 pipeline)
     ├── HL7/FHIR lab results  (structured parser)
     ├── Device telemetry  (time-series stream)
     └── Verbal dictation  (STT → v1 pipeline)
     │
     ▼
Patient timeline store (per-patient event graph)
     │
     ▼
Cross-shift synthesis engine
     │  "Summarize this patient's last 24h across all note types"
     │  "Flag any values that contradict the current assessment"
     │  "What has changed since the last attending note?"
     │
     ▼
Role-specific views
     ├── Nurse handoff summary (shift change)
     ├── Physician rounding summary (morning rounds)
     └── Charge nurse bed-status dashboard
```

**Architectural changes from v1:**
- Move from stateless extraction to a **patient context store** (PostgreSQL + pgvector for semantic retrieval within a patient's history)
- Add a **retrieval-augmented generation layer** for cross-note reasoning: "retrieve the last 3 lactate values before generating the assessment"
- **Streaming output** for real-time display as the note is being generated
- **Multi-tenant isolation** with unit-level access controls and full audit trail
- **EHR integration** via FHIR R4 write-back — structured note writes directly to the EHR as a DocumentReference resource

### 8.3 How This Tool Learns and Improves Over Time

**Feedback data collected:**
- Clinician edits: every field change between AI draft and final signed note is a labeled training pair
- Thumbs-down with reason: high-signal negative examples with clinician-stated failure mode
- Accept-as-is events: positive confirmation that the output was correct
- Override rate by field × note type × unit: tells us where to focus prompt improvement

**Incorporation mechanism:**

*Short loop (weekly):* Prompt engineering sprint. The 20 highest-override fields from the past week are reviewed by a clinical informaticist + ML engineer pair. Prompts are updated and regression-tested against the eval harness before deployment.

*Medium loop (monthly):* Fine-tuning candidate generation. Clinician-edited pairs are reviewed for quality, filtered to high-confidence correct examples, and used to fine-tune a smaller model (e.g., a distilled Claude variant) for cost reduction. The fine-tuned model runs A/B against the prompted model on a 10% traffic slice.

*Long loop (quarterly):* Schema evolution. As the tool matures, clinical teams will identify missing fields (e.g., "we need a pressure injury risk score section"). Schema changes go through a clinical governance review before deployment.

**Guardrails against drift and pathologies:**

- **Feedback loop poisoning:** clinician edits are not automatically treated as ground truth — a random 5% sample is reviewed by a senior nurse or physician before entering the training pipeline. This prevents a single miscalibrated clinician from skewing the model.
- **Distribution shift monitoring:** embedding-space monitoring (cosine distance from training distribution) flags note types the model has not seen before — these are routed to human review rather than auto-generated.
- **Acuity calibration audit:** monthly check that acuity distribution in AI output matches attending-assigned acuity. Systematic underestimation of criticality is caught before it becomes a pattern.
- **Prompt version pinning:** every production inference logs the prompt version used. If a regression is detected, rollback is a config change, not a model retrain.

**Keeping humans meaningfully in the loop:**

The tool should become less visible over time, not less accountable. As quality improves, the "clinician review" step should not be removed — it should get faster and more targeted. By month 6, the workflow is: AI generates the note, confidence flags highlight the 1–2 fields worth checking, clinician scans those fields and signs in under 60 seconds. The human is still the author of record. The AI's role is to do the first 80% of the documentation work; the human does the last 20% that matters most.

### 8.4 What Would Be Deprecated

**Single-note extraction as a standalone operation.** In v2, extraction is always contextualized by the patient's existing record. Running the pipeline on an isolated note without any patient history will be replaced by a retrieval-augmented call that automatically pulls prior context. The v1 pipeline remains as a fallback for new admissions with no prior record.

**Keyword-recall eval harness.** The current eval approach is a regression guard, not a quality measure. Once we have 1,000+ clinician-reviewed pairs, we replace it with an LLM-as-judge evaluator trained on those pairs — faster to run, more sensitive to semantic errors, and aligned to actual clinical quality rather than keyword presence.

**Prompt-only extraction for structured data types.** Vitals, labs, and device readings that come through HL7 feeds should be parsed deterministically, not extracted by LLM. By month 3, structured data sources have their own parsers and only true free text goes through the LLM. This cuts costs and eliminates a class of extraction errors entirely.
