"""Run from repository root: python -m monitoring.scripts.evaluate_data_drift --source heldout."""
import argparse
import json
from pathlib import Path

from monitoring.data_drift import SOURCES, approved_evaluation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=list(SOURCES), default="heldout")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = approved_evaluation(Path(__file__).resolve().parents[2], args.source)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "monitored_features", "drifted_features", "current_rows", "evaluated_at")}))


if __name__ == "__main__":
    main()
