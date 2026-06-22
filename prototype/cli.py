"""
CLI entry point.

Usage:
    python -m prototype.cli                          # interactive: paste note, Ctrl-D to submit
    python -m prototype.cli --file path/to/note.txt  # read from file
    python -m prototype.cli --json                   # output raw JSON instead of formatted text
"""

import argparse
import json
import sys

from .pipeline import format_soap_text, structure_note


def main():
    parser = argparse.ArgumentParser(
        description="Structure a raw clinical note into SOAP format."
    )
    parser.add_argument(
        "--file", "-f",
        metavar="PATH",
        help="Path to a plain-text file containing the clinical note.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="output_json",
        help="Output raw JSON instead of formatted text.",
    )
    args = parser.parse_args()

    if args.file:
        with open(args.file, "r") as fh:
            raw_note = fh.read()
    else:
        print("Paste the clinical note below. Press Ctrl-D (Mac/Linux) or Ctrl-Z (Windows) when done:\n")
        raw_note = sys.stdin.read()

    if not raw_note.strip():
        print("Error: no input provided.", file=sys.stderr)
        sys.exit(1)

    print("\nProcessing...\n")

    try:
        soap = structure_note(raw_note)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.output_json:
        print(json.dumps(soap.model_dump(), indent=2))
    else:
        print(format_soap_text(soap))


if __name__ == "__main__":
    main()
