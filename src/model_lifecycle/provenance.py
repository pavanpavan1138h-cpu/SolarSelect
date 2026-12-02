"""Hashes, code/version identity and environment facts recorded with every run."""
import hashlib
import importlib.metadata
import json
import platform
import subprocess
from pathlib import Path

LIBRARIES = ("numpy", "pandas", "scikit-learn", "scipy", "mlflow", "skops", "joblib")


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def md5_file(path):
    h = hashlib.md5()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_json(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def code_version(root):
    """Git commit if available, else the commit recorded in ARCHIVE_MANIFEST.json."""
    root = Path(root)
    try:
        top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
        if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root.resolve():
            raise OSError("Archive directory is not its own Git checkout")
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True,
                                   text=True, timeout=10).stdout.strip()
            return {"commit": out.stdout.strip(), "source": "git", "dirty": bool(dirty)}
    except (OSError, subprocess.SubprocessError):
        pass
    manifest = root / "ARCHIVE_MANIFEST.json"
    if manifest.exists():
        commit = json.loads(manifest.read_text()).get("git_commit")
        if commit:
            return {"commit": commit, "source": "ARCHIVE_MANIFEST.json", "dirty": None}
    return {"commit": "unknown", "source": "unavailable", "dirty": None}


def environment():
    versions = {}
    for lib in LIBRARIES:
        try:
            versions[lib] = importlib.metadata.version(lib)
        except importlib.metadata.PackageNotFoundError:
            versions[lib] = None
    return {"python": platform.python_version(), "platform": platform.platform(), "libraries": versions}


def dvc_md5_for(root, relative):
    """DVC-recorded MD5 of a tracked output from dvc.lock, or None when it is not a recorded output."""
    lock = Path(root) / "dvc.lock"
    if not lock.exists():
        return None
    import yaml
    for stage in (yaml.safe_load(lock.read_text()).get("stages") or {}).values():
        for out in stage.get("outs", []):
            if out.get("path") == relative:
                return out.get("md5")
    return None
