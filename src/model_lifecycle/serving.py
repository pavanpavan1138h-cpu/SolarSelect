"""API integration: serve exactly the production version named by the verified lifecycle pointer.

The existing API entry point (``app.backend.main``) is untouched. ``app.backend.versioned_main``
builds the same application with this provider, which fails closed (service NOT_READY) on any
pointer, ledger, hash, signature or parity problem; it never falls back to another model.
"""
import numpy as np
import pandas as pd

from app.backend.core.config import Settings
from app.backend.core.errors import APIError
from app.backend.model_loaders import LocalFrozenModelProvider
from app.backend.model_loaders.verified_registry import INTEGER_FEATURES, VerifiedRegistryModel
from src.energy_economics.types import ModelVariant
from src.model_lifecycle.policy import load_policy
from src.model_lifecycle.registry import LifecycleRegistry

UNITS = "kWh/kWp/day"


class VersionedRegistryProvider:
    def __init__(self, settings, directory=None):
        policy, self.policy_sha = load_policy(settings.root)
        self.registry = LifecycleRegistry(settings.root, policy, directory)
        self.reference = LocalFrozenModelProvider(settings)     # validated contract + frozen-artifact verification
        self.feature_names = self.reference.feature_names
        pointer = self.registry.read_pointer()
        pyfunc, raw, info = self.registry.load_model(pointer["version"])
        if info["tags"]["artifact_sha256"] != pointer["artifact_sha256"]:
            raise ValueError("pointer and registry disagree on the model bytes")
        self.parity = self.registry.smoke_check(pointer["version"], pyfunc, info)
        signature = {"inputs": [{"name": n, "type": "long" if n in INTEGER_FEATURES else "double"} for n in self.feature_names]}
        self.pointer, self.info, self.raw = pointer, info, raw
        self.model = VerifiedRegistryModel(pyfunc, self.reference, signature, {})
        self.version = pointer["version"]

    def is_ready(self):
        return self.model is not None and len(self.feature_names) == 29

    def validate_features(self, rows):
        return self.reference.validate_features(rows)

    def predict(self, rows, variant):
        if variant != ModelVariant.PRIMARY_EXTRA_TREES:
            raise APIError(409, "MODEL_VARIANT_NOT_ENABLED", "The versioned registry serves only the primary variant.")
        return np.asarray(self.model.predict(rows), dtype=float).reshape(-1)

    def _metrics(self):
        tags = self.info["tags"]
        if tags.get("source") == "frozen_phase5_import":
            m = self.reference.metadata
            return (m["peer_cohort_models"]["primary_model"]["test_metrics"],
                    m["chronological_partitions"]["test_held_out"])
        report = self.registry._load_evaluation(self.version, self.info)
        keep = ("mae", "rmse", "r2", "mae_pct_of_mean", "bias_actual_minus_pred")
        return ({k: report["candidate"]["metrics"][k] for k in keep},
                {"calendar_range": f"{report['windows']['eval_start']} to {report['windows']['eval_end']}",
                 "rows": report["windows"]["eval_rows"]})

    def get_provenance(self, variant):
        tags = self.info["tags"]
        metrics, window = self._metrics()
        return {"model_name": "Tuned ExtraTreesRegressor", "model_variant": ModelVariant.PRIMARY_EXTRA_TREES.value,
                "cohort": "peer_cohort", "evaluation_timestamp": self.pointer["activated_at"],
                "feature_count": len(self.feature_names), "source": "lifecycle_registry",
                "prediction_target": "daily_specific_yield", "units": UNITS,
                "feature_schema_fingerprint": self.reference.get_provenance(variant)["feature_schema_fingerprint"],
                "registered_name": self.pointer["registered_name"], "registered_version": self.version,
                "registered_alias": "production", "lifecycle_stage": "production",
                "registered_run_id": self.pointer["run_id"], "registered_artifact_fingerprint": tags["artifact_sha256"][:16],
                "previous_version": self.pointer["previous_version"], "activated_by": self.pointer["approved_by"],
                "ledger_seq": self.pointer["ledger_seq"], "training_end": tags["train_end"],
                "training_rows": int(tags["train_rows"]), "training_dataset_fingerprint": tags.get("dataset_sha256", tags.get("dvc_model_md5", ""))[:16],
                "git_commit": tags.get("git_commit", "frozen_phase5_import"), "offline_test_metrics": metrics,
                "evaluation_provenance": window, "serving_parity_max_abs_diff": self.parity["max_abs_diff"],
                "training_source": "UNISOLAR Campus 1, Melbourne, Australia"}


def create_versioned_provider(settings, directory=None):
    return VersionedRegistryProvider(settings, directory)


def create_versioned_app(settings=None, directory=None):
    from app.backend.main import create_app
    settings = settings or Settings(model_source="lifecycle_registry")
    return create_app(settings, provider_factory=lambda s: VersionedRegistryProvider(s, directory))


def verify_api_serves(root, directory=None, expected_version=None):
    """Boot the versioned API in-process and confirm it serves the expected version with matching predictions."""
    import json
    import tempfile
    from pathlib import Path
    from fastapi.testclient import TestClient
    scratch = tempfile.TemporaryDirectory()      # keep the check from writing observation rows into the project tree
    settings = Settings(root=root, model_source="lifecycle_registry", observation_db=Path(scratch.name) / "obs.sqlite3")
    with scratch, TestClient(create_versioned_app(settings, directory)) as client:
        ready = client.get("/api/v1/health/ready")
        out = {"ready_status_code": ready.status_code}
        if ready.status_code != 200:
            out.update(ok=False, startup=ready.json())
            return out
        info = client.get("/api/v1/model/info").json()
        policy, _ = load_policy(root)
        registry = LifecycleRegistry(root, policy, directory)
        frame = registry._smoke_frame()
        body = {"rows": [{"scenario": "historical_site_day", "features": {k: (int(v) if k in INTEGER_FEATURES else float(v)) for k, v in r.items()}}
                         for r in frame.to_dict("records")]}
        resp = client.post("/api/v1/predict/batch", json=body)
        served = [r["predicted_specific_yield_kwh_per_kwp_day"] for r in resp.json()["results"]] if resp.status_code == 200 else []
        pointer = registry.read_pointer()
        ref = json.loads((registry.dir / "smoke" / f"v{pointer['version']}.json").read_text())["predictions"]
        match = bool(served) and np.allclose(served, ref, rtol=0, atol=1e-9)
        want = str(expected_version) if expected_version is not None else pointer["version"]
        out.update(served_version=info.get("registered_version"), expected_version=want, predict_status_code=resp.status_code,
                   predictions_match_registered_reference=bool(match),
                   ok=bool(info.get("registered_version") == want and match and resp.status_code == 200))
        return out
