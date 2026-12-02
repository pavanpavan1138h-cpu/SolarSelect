#!/usr/bin/env python
"""Prove that Person 3's work is additive: every file in ARCHIVE_MANIFEST.json must still match its SHA-256.

Exit 0 when no pre-existing file was modified or removed. New files (Person 3's) are listed separately.
Cache/bytecode and runtime registry directories are ignored.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IGNORED_PARTS = {"__pycache__", ".pytest_cache", "model_registry"}


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as s:
        for b in iter(lambda: s.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    manifest = json.loads((ROOT / "ARCHIVE_MANIFEST.json").read_text())
    known = {f["path"]: f["sha256"] for f in manifest["files"]}
    modified = [p for p, h in known.items() if (ROOT / p).exists() and digest(ROOT / p) != h]
    missing = [p for p in known if not (ROOT / p).exists()]
    current = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and not IGNORED_PARTS & set(p.parts)}
    added = sorted(current - set(known) - {"ARCHIVE_MANIFEST.json", "ARCHIVE_INFO.txt"})
    result = {"manifest_files": len(known), "modified": modified, "missing": missing, "added_count": len(added), "added": added}
    print(json.dumps(result, indent=1))
    return 0 if not modified and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
