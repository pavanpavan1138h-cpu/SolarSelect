#!/usr/bin/env python
"""SolarSelect retraining & model-lifecycle CLI (Phase 9 Person 3).

  bootstrap   import the frozen Phase 5 champion as registry version 1 (production)
  status      show versions, aliases, ledger integrity and pointer consistency
  triggers    evaluate retraining triggers against a dataset (no training)
  retrain     triggers -> train candidate -> register -> evaluate -> validate/reject (never promotes)
  promote     promote a VALIDATED version to production (named approver required)
  rollback    restore a previously served version
  reconcile   rebuild aliases and the production pointer from the ledger
  reproduce   retrain on the frozen Phase 5 window and compare with the frozen champion
  verify-api  boot the versioned API in-process and check it serves the production version
  report      write evaluation/evidence reports for a version

All commands print JSON. State lives in model_registry/ (override with --registry-dir or LIFECYCLE_DIR).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.model_lifecycle.policy import load_policy                 # noqa: E402
from src.model_lifecycle.registry import LifecycleError, LifecycleRegistry  # noqa: E402
from governance.controls import GovernanceError


def _registry(args):
    policy, sha = load_policy(ROOT, args.policy)
    return policy, sha, LifecycleRegistry(ROOT, policy, args.registry_dir)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--registry-dir")
    p.add_argument("--policy")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bootstrap"); b.add_argument("--approved-by", required=True)
    sub.add_parser("status")
    for name in ("triggers", "retrain"):
        s = sub.add_parser(name)
        s.add_argument("--dataset"); s.add_argument("--as-of"); s.add_argument("--reason", help="manual retraining request (hard trigger)")
        if name == "retrain":
            s.add_argument("--actor", default="retraining-pipeline"); s.add_argument("--train-end")
            s.add_argument("--eval-start"); s.add_argument("--eval-end")
            s.add_argument("--force", action="store_true", help="train even if no trigger fired")
    pr = sub.add_parser("promote"); pr.add_argument("--version", required=True); pr.add_argument("--approved-by", required=True)
    rb = sub.add_parser("rollback"); rb.add_argument("--approved-by", required=True); rb.add_argument("--reason", required=True)
    rb.add_argument("--to-version")
    sub.add_parser("reconcile")
    sub.add_parser("reproduce")
    v = sub.add_parser("verify-api"); v.add_argument("--expect-version")
    rp = sub.add_parser("report"); rp.add_argument("--version", required=True); rp.add_argument("--out", required=True)
    args = p.parse_args(argv)

    policy, sha, reg = _registry(args)
    try:
        if args.cmd == "bootstrap":
            out = {"bootstrapped_version": reg.bootstrap(args.approved_by)}
        elif args.cmd == "status":
            out = reg.status()
        elif args.cmd == "triggers":
            from src.model_lifecycle.pipeline import check_triggers
            out = check_triggers(ROOT, policy, reg, dataset_path=args.dataset, as_of=args.as_of, manual_reason=args.reason)
        elif args.cmd == "retrain":
            from src.model_lifecycle.pipeline import run_retraining
            out = run_retraining(ROOT, policy, sha, reg, actor=args.actor, dataset_path=args.dataset, train_end=args.train_end,
                                 eval_start=args.eval_start, eval_end=args.eval_end, as_of=args.as_of,
                                 manual_reason=args.reason, force=args.force)
        elif args.cmd == "promote":
            out = reg.promote(args.version, args.approved_by)
        elif args.cmd == "rollback":
            out = reg.rollback(args.approved_by, args.reason, args.to_version)
        elif args.cmd == "reconcile":
            out = reg.reconcile()
        elif args.cmd == "reproduce":
            from src.model_lifecycle.pipeline import reproduce_frozen_champion
            out = reproduce_frozen_champion(ROOT, policy)
            out["ok"] = out["trees_identical_to_frozen_champion"] and out["two_fresh_runs_identical"]
        elif args.cmd == "verify-api":
            from src.model_lifecycle.serving import verify_api_serves
            out = verify_api_serves(ROOT, args.registry_dir, args.expect_version)
        elif args.cmd == "report":
            from src.model_lifecycle.reporting import write_reports
            out = write_reports(reg, args.version, Path(args.out))
        print(json.dumps(out, indent=2, default=str))
        return 0 if out.get("ok", True) is not False else 1
    except (LifecycleError, GovernanceError) as exc:
        print(json.dumps({"error": "LIFECYCLE_RULE_VIOLATION", "message": str(exc)}, indent=2))
        return 2


if __name__ == "__main__":
    sys.exit(main())
