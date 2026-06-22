"""
Eval harness entry point.

Usage:
    python -m prototype.eval.run_eval
    python -m prototype.eval.run_eval --cases data/eval_cases.json --verbose
"""

import argparse
import json
import sys
from pathlib import Path

from ..pipeline import structure_note
from .scorer import score_case

DEFAULT_CASES_PATH = Path(__file__).parent.parent.parent / "data" / "eval_cases.json"


def run_eval(cases_path: Path, verbose: bool = False) -> int:
    with open(cases_path) as f:
        cases = json.load(f)

    total = len(cases)
    passed = 0
    failed_ids = []

    print(f"Running eval on {total} cases...\n{'=' * 60}")

    for case in cases:
        case_id = case["id"]
        description = case["description"]
        raw_note = case["raw_note"]
        expected = case["expected"]

        print(f"\n[{case_id}] {description}")

        try:
            soap = structure_note(raw_note)
        except Exception as e:
            print(f"  ERROR: pipeline failed — {e}")
            failed_ids.append(case_id)
            continue

        result = score_case(soap, expected, case_id, description)

        status = "PASS" if result.passed else "FAIL"
        print(f"  Status: {status}  |  Overall recall: {result.overall_recall:.0%}")

        if result.acuity_correct is not None:
            acuity_str = "correct" if result.acuity_correct else f"WRONG (got '{soap.assessment.acuity}')"
            print(f"  Acuity: {acuity_str}")

        if verbose or not result.passed:
            for fr in result.field_results:
                print(f"  [{fr.field}] recall={fr.recall:.0%} | matched={fr.matched} | missed={fr.missed}")

        if result.passed:
            passed += 1
        else:
            failed_ids.append(case_id)

    print(f"\n{'=' * 60}")
    print(f"Results: {passed}/{total} passed")
    if failed_ids:
        print(f"Failed:  {', '.join(failed_ids)}")

    return 0 if passed == total else 1


def main():
    parser = argparse.ArgumentParser(description="Run SOAP extraction eval suite.")
    parser.add_argument(
        "--cases", "-c",
        type=Path,
        default=DEFAULT_CASES_PATH,
        help="Path to eval_cases.json",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print per-field results for all cases, not just failures.",
    )
    args = parser.parse_args()

    exit_code = run_eval(args.cases, verbose=args.verbose)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
