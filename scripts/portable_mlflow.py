"""Create a machine-local MLflow tracking copy without changing historical runs."""

import argparse
import shutil
import sqlite3
from pathlib import Path


def prepare(source: Path, destination: Path) -> None:
    source = source.resolve()
    destination = destination.resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ValueError(f"Destination must be empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source / "mlruns", destination / "mlruns")
    shutil.copy2(source / "mlflow.db", destination / "mlflow.db")
    database = destination / "mlflow.db"
    with sqlite3.connect(database) as conn:
        runs = conn.execute("SELECT run_uuid, experiment_id, artifact_uri FROM runs").fetchall()
        for run_id, experiment_id, previous_uri in runs:
            # Only relocate records for artifacts actually present in the source.
            # Empty legacy runs remain untouched rather than claiming artifacts exist.
            artifacts = destination / "mlruns" / run_id / "artifacts"
            if artifacts.is_dir():
                conn.execute("UPDATE runs SET artifact_uri=? WHERE run_uuid=?",
                             (artifacts.as_uri(), run_id))
        for experiment_id, old_location in conn.execute(
                "SELECT experiment_id, artifact_location FROM experiments").fetchall():
            conn.execute("UPDATE experiments SET artifact_location=? WHERE experiment_id=?",
                         ((destination / "mlruns" / str(experiment_id)).as_uri(), experiment_id))
        assert conn.execute("SELECT count(*) FROM runs").fetchone()[0] == len(runs)
    print(f"Portable tracking copy: {database}")
    print("After transferring the entire directory, run this command again at the destination "
          "with that directory as --source and a fresh --destination to rebase its file URIs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.cwd())
    parser.add_argument("--destination", type=Path, required=True)
    arguments = parser.parse_args()
    prepare(arguments.source, arguments.destination)
