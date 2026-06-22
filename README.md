# Clinical Documentation Structuring Engine

Transforms unstructured clinical notes (nurse notes, verbal dictations, physician progress notes) into validated SOAP-format documentation using Claude claude-sonnet-4-6.

---

## Setup

**Requirements:** Python 3.11+, an Anthropic API key.

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your API key
cp .env.example .env
# Edit .env and add your key, then:
export ANTHROPIC_API_KEY=your_key_here
```

---

## Usage

### Structure a note interactively (paste + Ctrl-D)
```bash
python -m prototype.cli
```

### Structure a note from a file
```bash
python -m prototype.cli --file data/synthetic_notes.json
# Or point to any plain-text file:
python -m prototype.cli --file /path/to/note.txt
```

### Output raw JSON instead of formatted text
```bash
python -m prototype.cli --json
```

### Example (quick test)
```bash
echo "68yo M, COPD exacerbation. SOB overnight. HR 102, BP 138/88, O2 sat 88% on 2L, increased to 4L. Wheezing bilat. On Duonebs q4h. CXR ordered." | python -m prototype.cli
```

---

## Run the Eval Suite

```bash
python -m prototype.eval.run_eval
```

Verbose output (shows per-field results for all cases):
```bash
python -m prototype.eval.run_eval --verbose
```

The eval runs 8 hand-crafted clinical scenarios against expected SOAP field content. Pass threshold: ≥75% keyword recall per section AND correct acuity classification. Target: 7/8 passing.

---

## Project Structure

```
IMDSoft/
├── DESIGN.md                    # Full design document (read this first)
├── README.md                    # This file
├── requirements.txt
├── .env.example
├── data/
│   ├── synthetic_notes.json     # 10 synthetic raw clinical notes
│   └── eval_cases.json          # 8 eval cases with expected SOAP output
└── prototype/
    ├── schemas.py               # Pydantic SOAP schema
    ├── prompts.py               # All LLM prompts (versioned)
    ├── pipeline.py              # Core pipeline: extract → validate → retry → format
    ├── cli.py                   # CLI entry point
    └── eval/
        ├── scorer.py            # Field-level keyword recall scoring
        └── run_eval.py          # Eval harness runner
```

---

## Model and API Key

- **Model:** `claude-sonnet-4-6` (Anthropic)
- **API key:** Set `ANTHROPIC_API_KEY` as an environment variable (see `.env.example`)
- **Estimated cost per note:** ~$0.002–0.005 per run at prototype scale (2–4K tokens per call)

---

## Limitations

- **No PHI handling:** this prototype sends notes to the Anthropic API as-is. Do not use with real patient data without de-identification preprocessing and a signed BAA with Anthropic.
- **No EHR integration:** output is JSON or formatted text only; no FHIR write-back.
- **No audio input:** input must be plain text; speech-to-text is out of scope for this prototype.
- **Single-note scope:** the pipeline processes one note at a time with no cross-note context or patient history retrieval.
- **Retry cap:** parse failures retry once; a second failure raises an exception rather than returning partial output.
