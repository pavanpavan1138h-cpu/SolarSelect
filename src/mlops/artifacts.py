"""Portable reads of existing local MLflow artifacts without rewriting registry records."""
from pathlib import Path
from urllib.parse import unquote, urlparse
import re

ROOT = Path(__file__).resolve().parents[2]


def resolve_local_artifacts(uri, root=ROOT):
    parsed = urlparse(uri)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        raise ValueError("Only local file artifact locations are supported by this view.")
    path = Path(unquote(parsed.path))
    # urlparse retains the leading slash on Windows drive URLs.
    if re.match(r"^/[A-Za-z]:/", str(path).replace("\\", "/")):
        path = Path(str(path)[1:])
    root = Path(root).resolve()
    native = path.resolve()
    if native.is_relative_to(root / "mlruns") and native.exists():
        return native
    # Restrict relocation to this project's known historical run/model layout.
    parts = unquote(parsed.path).split("/")
    for i in range(len(parts) - 3):
        if parts[i:i + 2] != ["SolarSelect", "mlruns"]:
            continue
        suffix = parts[i + 2:]
        valid = (len(suffix) == 2 and re.fullmatch(r"[a-f0-9]{32}", suffix[0]) and suffix[1] == "artifacts")
        valid_model = (len(suffix) == 3 and suffix[0] == "models" and
                       re.fullmatch(r"m-[a-f0-9]{32}", suffix[1]) and suffix[2] == "artifacts")
        if valid or valid_model:
            target = (root / "mlruns" / Path(*suffix)).resolve()
            if target.is_relative_to(root / "mlruns") and target.is_dir():
                return target
    # A temporary native MLflow repository used in isolated tests is already valid.
    if native.is_dir():
        return native
    raise FileNotFoundError("The recorded artifact directory is unavailable locally.")


def tracking_client(tracking_uri, root=ROOT):
    """Return the normal MLflow client with portable local artifact reads only."""
    from mlflow.tracking import MlflowClient
    from mlflow.store.artifact.local_artifact_repo import LocalArtifactRepository

    class PortableClient(MlflowClient):
        def _local_repository(self, run_id):
            uri = self.get_run(run_id).info.artifact_uri
            if urlparse(uri).scheme != "file":
                return None
            try:
                local = resolve_local_artifacts(uri, root)
            except FileNotFoundError:
                return None
            return LocalArtifactRepository(local.as_uri())

        def list_artifacts(self, run_id, path=None):
            repository = self._local_repository(run_id)
            return repository.list_artifacts(path) if repository else super().list_artifacts(run_id, path)

        def download_artifacts(self, run_id, path, dst_path=None):
            repository = self._local_repository(run_id)
            return repository.download_artifacts(path, dst_path) if repository else super().download_artifacts(run_id, path, dst_path)

    return PortableClient(tracking_uri)
