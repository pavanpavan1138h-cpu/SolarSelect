from pathlib import Path
import hashlib

import pytest

from src.mlops.artifacts import resolve_local_artifacts, tracking_client, ROOT


def test_historical_artifact_path_relocation_is_read_only():
    db = ROOT / "mlflow.db"
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    client = tracking_client("sqlite:///" + db.as_posix())
    run_id = "4b451f68e1c04de49875b095a4defd40"
    names = {x.path for x in client.list_artifacts(run_id, "visualizations")}
    assert "visualizations/actual_vs_predicted.png" in names
    path = Path(client.download_artifacts(run_id, "visualizations/actual_vs_predicted.png"))
    assert path.is_file() and path.read_bytes().startswith(b"\x89PNG")
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("uri", ["https://example.com/artifacts", "file:///missing/SolarSelect/mlruns/../../artifacts"])
def test_unrecognized_or_escaping_artifact_location_rejected(uri):
    with pytest.raises((ValueError, FileNotFoundError)):
        resolve_local_artifacts(uri)
