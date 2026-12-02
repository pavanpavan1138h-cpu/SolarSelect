"""Append-only, hash-chained lifecycle ledger (JSON Lines).

Every state change (registration, evaluation, validation, promotion, rollback) is
written here FIRST (write-ahead). MLflow aliases and the production pointer are
projections of the ledger and can be rebuilt from it after a crash.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from src.model_lifecycle.locking import exclusive_file_lock

GENESIS = "0" * 64


class LedgerError(RuntimeError):
    pass


def _digest(entry):
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _valid_fields(entry):
    required = {'seq', 'ts', 'event', 'version', 'actor', 'details', 'prev_hash', 'hash'}
    if not isinstance(entry, dict) or not required.issubset(entry):
        return False
    if type(entry['seq']) is not int or entry['seq'] < 1 or not isinstance(entry['details'], dict):
        return False
    for key in ('event', 'actor'):
        if not isinstance(entry[key], str) or not entry[key].strip() or len(entry[key]) > 128:
            return False
    if entry['version'] is not None and not isinstance(entry['version'], str):
        return False
    try:
        stamp = datetime.fromisoformat(entry['ts'].replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            return False
        json.dumps(entry, allow_nan=False)
    except (TypeError, ValueError, AttributeError):
        return False
    return True


class Ledger:
    def __init__(self, path):
        self.path = Path(path)

    def entries(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def verify(self):
        """Return (ok, problems). Detects edited, removed or reordered entries."""
        problems, prev = [], GENESIS
        try:
            entries = self.entries()
        except (OSError, ValueError):
            return False, ['ledger is unreadable or malformed JSON']
        for i, e in enumerate(entries, start=1):
            if not _valid_fields(e):
                problems.append(f"entry {i}: missing or invalid audit fields")
                continue
            if e.get("seq") != i:
                problems.append(f"entry {i}: sequence is {e.get('seq')}")
            if e.get("prev_hash") != prev:
                problems.append(f"entry {i}: broken chain")
            if e.get("hash") != _digest(e):
                problems.append(f"entry {i}: content hash mismatch")
            prev = e.get("hash")
        return not problems, problems

    def head_hash(self):
        entries = self.entries()
        return entries[-1]["hash"] if entries else GENESIS

    def append(self, event, *, version=None, actor="system", **details):
        check = {'seq': 1, 'ts': datetime.now(timezone.utc).isoformat(), 'event': event, 'version': None if version is None else str(version),
                 'actor': actor, 'details': details, 'prev_hash': GENESIS, 'hash': GENESIS}
        if not _valid_fields(check):
            raise LedgerError('missing or invalid audit fields')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with exclusive_file_lock(self.path), open(self.path, "a+", encoding="utf-8") as stream:
            ok, problems = self.verify()
            if not ok:
                raise LedgerError(f"ledger integrity failure: {problems[0]}")
            existing = self.entries()
            entry = {"seq": len(existing) + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "event": event, "version": None if version is None else str(version), "actor": actor,
                     "details": details, "prev_hash": existing[-1]["hash"] if existing else GENESIS}
            entry["hash"] = _digest(entry)
            stream.write(json.dumps(entry, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        return entry

    def desired_production(self):
        """(production version, previous version, seq) implied by the ledger, or (None, None, 0)."""
        prod = prev = None
        seq = 0
        for e in self.entries():
            if e["event"] in ("BOOTSTRAPPED", "PROMOTED", "ROLLED_BACK"):
                prod, prev, seq = e["version"], e["details"].get("previous_version"), e["seq"]
        return prod, prev, seq

    def ever_production(self, version):
        return any(e["event"] in ("BOOTSTRAPPED", "PROMOTED", "ROLLED_BACK") and e["version"] == str(version)
                   for e in self.entries())
