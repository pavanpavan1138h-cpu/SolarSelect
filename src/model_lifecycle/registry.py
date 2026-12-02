"""Lifecycle registry: MLflow model registry + stage machine + production pointer + rollback.

State lives in its own directory (default ``model_registry/``), never in the Phase 5
``mlflow.db`` or the Person 1/2 registry snapshot:

    model_registry/lifecycle.db          MLflow tracking + model registry (SQLite)
    model_registry/artifacts/            MLflow artifact root (model.skops packages)
    model_registry/ledger.jsonl          write-ahead, hash-chained event log (source of truth)
    model_registry/production.json       pointer the API reads at startup (projection of the ledger)
    model_registry/evaluations/v<N>.json evaluation reports bound to a version by SHA-256
    model_registry/smoke/v<N>.json       reference predictions used for load-time parity checks

Stages (tag ``lifecycle_stage``): candidate -> validated -> production -> archived,
or candidate -> rejected. Aliases: candidate, validated, production, previous-production.
"""
import hashlib
import importlib.metadata
import json
import os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlparse

import numpy as np
import pandas as pd

from app.backend.model_loaders.verified_registry import INTEGER_FEATURES
from src.model_lifecycle.dataset import contract_features
from src.model_lifecycle.ledger import Ledger
from src.model_lifecycle.provenance import sha256_file, sha256_json

SMOKE_FILE = "data/processed/unisolar/peer_cohort/test.csv"
EXPERIMENT = "SolarSelect-Retraining"
ALIASES = ("candidate", "validated", "production", "previous-production")
REQUIRED_LIBRARIES = {"mlflow": "3.18.0", "scikit-learn": "1.7.2", "skops": "0.16.0"}


class LifecycleError(RuntimeError):
    """A lifecycle rule was violated; the operation changed nothing."""


def serving_signature(names):
    from mlflow.models import ModelSignature
    from mlflow.types import ColSpec, Schema
    return ModelSignature(Schema([ColSpec("long" if n in INTEGER_FEATURES else "double", n) for n in names]),
                          Schema([ColSpec("double", "target_daily_yield")]))


def cast_for_signature(frame):
    """Integer-valued features become int64 (as the registered signature requires); no rounding is ever applied."""
    out = frame.copy()
    for name in INTEGER_FEATURES & set(out.columns):
        if not (out[name] % 1 == 0).all():
            raise LifecycleError(f"feature {name} requires exact integral values")
        out[name] = out[name].astype("int64")
    return out


class LifecycleRegistry:
    def __init__(self, root, policy, directory=None):
        self.root = Path(root).resolve()
        self.policy = policy
        self.name = policy["model"]["registered_name"]
        self.names = contract_features()
        self.dir = Path(directory or os.getenv("LIFECYCLE_DIR") or self.root / "model_registry").resolve()
        self.db = self.dir / "lifecycle.db"
        self.uri = f"sqlite:///{self.db}"
        self.ledger = Ledger(self.dir / "ledger.jsonl")
        self.pointer_path = self.dir / "production.json"

    # ------------------------------------------------------------------ MLflow plumbing
    @contextmanager
    def _tracking(self):
        import mlflow
        previous = (mlflow.get_tracking_uri(), mlflow.get_registry_uri())
        mlflow.set_tracking_uri(self.uri)
        mlflow.set_registry_uri(self.uri)
        try:
            yield mlflow
        finally:
            mlflow.set_tracking_uri(previous[0])
            mlflow.set_registry_uri(previous[1])

    @property
    def client(self):
        from mlflow import MlflowClient
        return MlflowClient(tracking_uri=self.uri, registry_uri=self.uri)

    def exists(self):
        return self.db.exists() and bool(self.ledger.entries())

    def _experiment_id(self, mlflow):
        exp = mlflow.get_experiment_by_name(EXPERIMENT)
        if exp is not None:
            return exp.experiment_id
        return mlflow.create_experiment(EXPERIMENT, artifact_location=(self.dir / "artifacts").as_uri())

    def _resolve_artifact_dir(self, location):
        """Map a stored file URI onto this directory so a copied/relocated registry still resolves."""
        path = Path(unquote(urlparse(location).path))
        if path.exists():
            return path
        marker = "artifacts"
        parts = path.parts
        if marker in parts:
            relocated = self.dir / Path(*parts[parts.index(marker):])
            if relocated.exists():
                return relocated
        raise LifecycleError("model artifact directory not found for registered version")

    # ------------------------------------------------------------------ version metadata
    def version_info(self, version):
        v = self.client.get_model_version(self.name, str(version))
        tags = dict(v.tags)
        if not v.source.startswith("models:/m-"):
            raise LifecycleError("unexpected model version source")
        model_id = v.source.split("models:/", 1)[1]
        logged = self.client.get_logged_model(model_id)
        return {"version": str(v.version), "run_id": v.run_id, "model_id": model_id, "tags": tags,
                "stage": tags.get("lifecycle_stage"), "artifact_dir": self._resolve_artifact_dir(logged.artifact_location)}

    def list_versions(self):
        if not self.db.exists():
            return []
        out = []
        holders = {a: self._alias_target(a) for a in ALIASES}
        for v in self.client.search_model_versions(f"name='{self.name}'"):
            out.append({"version": int(v.version), "stage": v.tags.get("lifecycle_stage"),
                        "aliases": sorted(a for a, t in holders.items() if t == str(v.version)),
                        "run_id": v.run_id, "train_end": v.tags.get("train_end"),
                        "verdict": v.tags.get("evaluation_verdict")})
        return sorted(out, key=lambda r: r["version"])

    def champion_meta(self, version):
        t = self.version_info(version)["tags"]
        return {"version": str(version), "train_end": t["train_end"], "train_rows": int(t["train_rows"]),
                "reference_mae": float(t["reference_mae"]), "artifact_sha256": t["artifact_sha256"]}

    def production_version(self):
        return self.ledger.desired_production()[0]

    # ------------------------------------------------------------------ loading with verification
    def load_model(self, version):
        """Verify bytes, descriptor, signature and trust policy BEFORE deserialising; return (pyfunc, raw, info)."""
        import skops.io
        import yaml
        info = self.version_info(version)
        d, tags = info["artifact_dir"], info["tags"]
        skops_file = d / "model.skops"
        if sha256_file(skops_file) != tags.get("artifact_sha256"):
            raise LifecycleError(f"version {version}: model.skops SHA-256 differs from the registered value")
        for lib, expected in REQUIRED_LIBRARIES.items():
            if importlib.metadata.version(lib) != expected:
                raise LifecycleError(f"{lib} {importlib.metadata.version(lib)} differs from reviewed {expected}")
        desc = yaml.safe_load((d / "MLmodel").read_text(encoding="utf-8"))
        flavors = desc["flavors"]
        trusted = set(self.policy["model"]["trusted_skops_types"])
        if set(flavors) != {"python_function", "sklearn"} or flavors["python_function"].get("code") or flavors["sklearn"].get("code"):
            raise LifecycleError("unapproved MLflow flavor or custom code in package")
        if flavors["sklearn"].get("serialization_format") != "skops" or flavors["python_function"].get("model_path") != "model.skops":
            raise LifecycleError("only the code-free skops package is permitted")
        if set(flavors["sklearn"].get("skops_trusted_types") or []) != trusted:
            raise LifecycleError("unapproved skops trusted-type declaration")
        sig_inputs = json.loads(desc["signature"]["inputs"])
        if [s["name"] for s in sig_inputs] != self.names or any(
                s["type"] != ("long" if s["name"] in INTEGER_FEATURES else "double") or s.get("required") is not True
                for s in sig_inputs):
            raise LifecycleError("registered signature differs from the 29-feature serving contract")
        if json.loads(desc["signature"]["outputs"]) != [{"type": "double", "name": "target_daily_yield", "required": True}]:
            raise LifecycleError("registered output signature mismatch")
        if set(skops.io.get_untrusted_types(file=skops_file)) != trusted:
            raise LifecycleError("unexpected serialized types; model was not loaded")
        import mlflow.pyfunc
        from sklearn.ensemble import ExtraTreesRegressor
        pyfunc = mlflow.pyfunc.load_model(str(d))
        raw = pyfunc._model_impl.get_raw_model()
        if type(raw) is not ExtraTreesRegressor or list(raw.feature_names_in_) != self.names:
            raise LifecycleError("registered estimator type or feature order mismatch")
        return pyfunc, raw, info

    # ------------------------------------------------------------------ smoke reference
    def _smoke_frame(self):
        from src.model_lifecycle.csv_compat import read_phase5_csv
        n = self.policy["promotion"]["serving_smoke_rows"]
        return read_phase5_csv(self.root / SMOKE_FILE, nrows=n)[self.names]

    def _write_smoke(self, version, raw):
        frame = self._smoke_frame()
        record = {"version": str(version), "rows": len(frame), "input_sha256": sha256_json(frame.to_dict("records")),
                  "predictions": [float(x) for x in raw.predict(frame)]}
        path = self.dir / "smoke" / f"v{version}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=1, sort_keys=True))
        return sha256_file(path)

    def smoke_check(self, version, pyfunc=None, info=None):
        """Serving-path parity: the loaded package must reproduce the predictions stored at registration."""
        if pyfunc is None:
            pyfunc, _, info = self.load_model(version)
        info = info or self.version_info(version)
        path = self.dir / "smoke" / f"v{version}.json"
        if not path.exists() or sha256_file(path) != info["tags"].get("smoke_reference_sha256"):
            raise LifecycleError(f"version {version}: smoke reference missing or altered")
        ref = json.loads(path.read_text())
        frame = self._smoke_frame()
        if sha256_json(frame.to_dict("records")) != ref["input_sha256"]:
            raise LifecycleError("smoke input rows changed since registration")
        got = np.asarray(pyfunc.predict(cast_for_signature(frame)), float).reshape(-1)
        atol = self.policy["promotion"]["serving_parity_atol"]
        if got.shape != (len(frame),) or not np.isfinite(got).all() or not np.allclose(got, ref["predictions"], rtol=0, atol=atol):
            raise LifecycleError(f"version {version}: loaded model does not reproduce its registered predictions")
        return {"rows": len(frame), "max_abs_diff": float(np.max(np.abs(got - np.asarray(ref["predictions"]))))}

    # ------------------------------------------------------------------ registration
    def _register(self, model, *, run_name, params, metrics, tags, version_tags, artifacts=None):
        from mlflow.models import infer_signature  # noqa: F401  (kept for parity with Person 1's script)
        example = cast_for_signature(self._smoke_frame().head(2))
        pins = [f"mlflow=={REQUIRED_LIBRARIES['mlflow']}", f"scikit-learn=={REQUIRED_LIBRARIES['scikit-learn']}",
                f"skops=={REQUIRED_LIBRARIES['skops']}"]
        self.dir.mkdir(parents=True, exist_ok=True)
        with self._tracking() as mlflow:
            with mlflow.start_run(experiment_id=self._experiment_id(mlflow), run_name=run_name) as run:
                mlflow.log_params({k: ("" if v is None else v) for k, v in params.items()})
                mlflow.log_metrics({k: float(v) for k, v in metrics.items()})
                mlflow.set_tags(tags)
                for name, obj in (artifacts or {}).items():
                    mlflow.log_dict(obj, name)
                info = mlflow.sklearn.log_model(
                    model, name="model", serialization_format="skops",
                    skops_trusted_types=list(self.policy["model"]["trusted_skops_types"]),
                    signature=serving_signature(self.names), input_example=example,
                    registered_model_name=self.name, pip_requirements=pins)
            version = str(info.registered_model_version)
        client = self.client
        info_v = self.version_info(version)
        sha = sha256_file(info_v["artifact_dir"] / "model.skops")
        smoke_sha = self._write_smoke(version, model)
        for key, value in {**version_tags, "artifact_sha256": sha, "smoke_reference_sha256": smoke_sha,
                           "registered_name": self.name, "units": self.policy["model"]["units"],
                           "feature_count": str(len(self.names))}.items():
            client.set_model_version_tag(self.name, version, key, str(value))
        return version, run.info.run_id, sha

    def _set_stage(self, version, stage):
        self.client.set_model_version_tag(self.name, str(version), "lifecycle_stage", stage)

    def _set_alias(self, alias, version):
        client = self.client
        if version is None:
            try:
                client.delete_registered_model_alias(self.name, alias)
            except Exception:  # alias absent
                pass
        else:
            client.set_registered_model_alias(self.name, alias, str(version))

    def _alias_target(self, alias):
        try:
            return str(self.client.get_model_version_by_alias(self.name, alias).version)
        except Exception:
            return None

    def register_candidate(self, model, *, run_name, params, metrics, tags, version_tags, artifacts, actor):
        if not self.exists():
            raise LifecycleError("registry is not initialised; run `bootstrap` first")
        version, run_id, sha = self._register(model, run_name=run_name, params=params, metrics=metrics, tags=tags,
                                              version_tags={**version_tags, "lifecycle_stage": "candidate"},
                                              artifacts=artifacts)
        self.ledger.append("CANDIDATE_REGISTERED", version=version, actor=actor, run_id=run_id, artifact_sha256=sha,
                           train_end=version_tags.get("train_end"), dataset_sha256=version_tags.get("dataset_sha256"))
        self._set_alias("candidate", version)
        return version

    # ------------------------------------------------------------------ evaluation, validation
    def record_evaluation(self, version, report, actor):
        info = self.version_info(version)
        if report["candidate"]["version"] != str(version) or report["candidate"]["artifact_sha256"] != info["tags"]["artifact_sha256"]:
            raise LifecycleError("evaluation report does not describe this version's artifact")
        path = self.dir / "evaluations" / f"v{version}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=1, sort_keys=True, default=str))
        sha = sha256_file(path)
        client = self.client
        client.set_model_version_tag(self.name, str(version), "evaluation_report_sha256", sha)
        client.set_model_version_tag(self.name, str(version), "evaluation_verdict", report["verdict"])
        m = report["candidate"]["metrics"]
        for key in ("mae", "rmse", "r2", "bias_actual_minus_pred", "mae_pct_of_mean"):
            client.log_metric(info["run_id"], f"eval_{key}", float(m[key]))
        client.log_metric(info["run_id"], "eval_relative_mae_change_pct", float(report["relative_change_vs_champion_pct"]["mae"]))
        client.log_artifact(info["run_id"], str(path), artifact_path="evaluation")
        self.ledger.append("EVALUATED", version=version, actor=actor, verdict=report["verdict"],
                           improvement=report["improvement"], failed_checks=report["failed_checks"], report_sha256=sha)
        return sha

    def _load_evaluation(self, version, info):
        path = self.dir / "evaluations" / f"v{version}.json"
        if not path.exists():
            raise LifecycleError(f"version {version} has no evaluation report")
        if sha256_file(path) != info["tags"].get("evaluation_report_sha256"):
            raise LifecycleError(f"version {version}: evaluation report was altered after it was recorded")
        return json.loads(path.read_text())

    def validate(self, version, actor):
        """Apply the evaluation verdict: ACCEPT -> validated, REJECT -> rejected."""
        info = self.version_info(version)
        if info["stage"] != "candidate":
            raise LifecycleError(f"only a candidate can be validated; version {version} is {info['stage']}")
        report = self._load_evaluation(version, info)
        if report["verdict"] == "ACCEPT":
            previous = self._alias_target("validated")
            if previous and previous != str(version):
                self._set_stage(previous, "archived")
            self.ledger.append("VALIDATED", version=version, actor=actor, report_sha256=info["tags"]["evaluation_report_sha256"])
            self._set_stage(version, "validated")
            self._set_alias("validated", version)
        else:
            self.ledger.append("REJECTED", version=version, actor=actor, failed_checks=report["failed_checks"])
            self._set_stage(version, "rejected")
        if self._alias_target("candidate") == str(version):
            self._set_alias("candidate", None)
        return self.version_info(version)["stage"]

    # ------------------------------------------------------------------ promotion, rollback
    def promote(self, version, approved_by):
        version = str(version)
        from governance.controls import protected_guard
        protected_guard(self, 'promote', version, approved_by)
        if self.policy["promotion"]["require_named_approver"] and not (approved_by or "").strip():
            raise LifecycleError("promotion requires a named approver")
        info = self.version_info(version)
        if info["stage"] != "validated" or self._alias_target("validated") != version:
            raise LifecycleError(f"version {version} is '{info['stage']}', not validated; only validated models can be promoted")
        report = self._load_evaluation(version, info)
        if report["verdict"] != self.policy["promotion"]["required_evaluation_verdict"]:
            raise LifecycleError("evaluation verdict is not ACCEPT")
        if report["candidate"]["artifact_sha256"] != info["tags"]["artifact_sha256"]:
            raise LifecycleError("evaluation was produced for different model bytes")
        current, _, _ = self.ledger.desired_production()
        if report["champion"]["version"] != current:
            raise LifecycleError(f"evaluation compared against version {report['champion']['version']} but production is "
                                 f"{current}; re-evaluate against the current production model")
        pyfunc, _, info = self.load_model(version)   # fail closed BEFORE any state change
        smoke = self.smoke_check(version, pyfunc, info)
        event = self.ledger.append("PROMOTED", version=version, actor=approved_by, previous_version=current,
                                   evaluation_report_sha256=info["tags"]["evaluation_report_sha256"],
                                   artifact_sha256=info["tags"]["artifact_sha256"], smoke=smoke)
        self.reconcile()
        return {"promoted": version, "previous": current, "ledger_seq": event["seq"]}

    def rollback(self, approved_by, reason, to_version=None):
        from governance.controls import protected_guard
        protected_guard(self, 'rollback', str(to_version or self.ledger.desired_production()[1] or 'none'), approved_by)
        if not (approved_by or "").strip() or not (reason or "").strip():
            raise LifecycleError("rollback requires an approver and a reason")
        current, previous, _ = self.ledger.desired_production()
        target = str(to_version) if to_version is not None else previous
        if target is None:
            raise LifecycleError("no previous production version is recorded; pass --to-version explicitly")
        if target == current:
            raise LifecycleError("target is already the production version")
        if not self.ledger.ever_production(target):
            raise LifecycleError(f"version {target} was never in production; rollback only restores previously served versions")
        info = self.version_info(target)
        if info["stage"] == "rejected":
            raise LifecycleError(f"version {target} was rejected and cannot be restored")
        pyfunc, _, info = self.load_model(target)
        smoke = self.smoke_check(target, pyfunc, info)
        predecessor = None
        for e in self.ledger.entries():
            if e["event"] in ("BOOTSTRAPPED", "PROMOTED") and e["version"] == target:
                predecessor = e["details"].get("previous_version")
        event = self.ledger.append("ROLLED_BACK", version=target, actor=approved_by, previous_version=predecessor,
                                   rolled_back_from=current, reason=reason, artifact_sha256=info["tags"]["artifact_sha256"],
                                   smoke=smoke)
        self.reconcile()
        client = self.client
        client.set_model_version_tag(self.name, str(current), "rolled_back", "true")
        client.set_model_version_tag(self.name, str(current), "rollback_reason", reason)
        return {"production": target, "rolled_back_from": current, "ledger_seq": event["seq"]}

    # ------------------------------------------------------------------ projection of ledger -> aliases + pointer
    def _write_pointer(self, version, previous, seq):
        info = self.version_info(version)
        entry = next(e for e in self.ledger.entries() if e["seq"] == seq)
        body = {"schema": 1, "registered_name": self.name, "version": str(version),
                "previous_version": previous, "artifact_sha256": info["tags"]["artifact_sha256"],
                "run_id": info["run_id"], "model_id": info["model_id"], "ledger_seq": seq,
                "ledger_event_hash": entry["hash"], "event": entry["event"], "approved_by": entry["actor"],
                "activated_at": entry["ts"]}
        body["pointer_sha256"] = sha256_json(body)
        tmp = self.pointer_path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(body, indent=1, sort_keys=True))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, self.pointer_path)   # atomic: a reader sees the old or the new pointer, never a partial one
        return body

    def reconcile(self):
        """Make MLflow aliases/stages and the pointer match the ledger (idempotent crash recovery)."""
        ok, problems = self.ledger.verify()
        if not ok:
            raise LifecycleError(f"ledger integrity failure: {problems[0]}")
        prod, prev, seq = self.ledger.desired_production()
        if prod is None:
            raise LifecycleError("ledger records no production version")
        for v in self.list_versions():
            if v["stage"] == "production" and str(v["version"]) != prod:
                self._set_stage(v["version"], "archived")
        self._set_stage(prod, "production")
        self._set_alias("production", prod)
        self._set_alias("previous-production", prev)
        for alias in ("validated", "candidate"):
            if self._alias_target(alias) == prod:
                self._set_alias(alias, None)
        return self._write_pointer(prod, prev, seq)

    def read_pointer(self):
        """Pointer used by the API. Raises LifecycleError on any inconsistency (fail closed)."""
        try:
            body = json.loads(self.pointer_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise LifecycleError(f"production pointer unreadable ({type(exc).__name__}); run `status` / `reconcile`") from None
        claimed = body.pop("pointer_sha256", None)
        if claimed != sha256_json(body):
            raise LifecycleError("production pointer failed its integrity check")
        ok, problems = self.ledger.verify()
        if not ok:
            raise LifecycleError(f"ledger integrity failure: {problems[0]}")
        entry = next((e for e in self.ledger.entries() if e["seq"] == body["ledger_seq"]), None)
        if entry is None or entry["hash"] != body["ledger_event_hash"] or entry["version"] != body["version"]:
            raise LifecycleError("production pointer does not match the ledger")
        if self.ledger.desired_production()[0] != body["version"]:
            raise LifecycleError("production pointer is stale relative to the ledger; run `reconcile`")
        return body

    def status(self):
        report = {"directory": str(self.dir), "initialised": self.exists(), "versions": self.list_versions()}
        if not self.exists():
            return report
        ok, problems = self.ledger.verify()
        prod, prev, seq = self.ledger.desired_production()
        report.update(ledger={"entries": len(self.ledger.entries()), "intact": ok, "problems": problems},
                      production_per_ledger=prod, previous_per_ledger=prev,
                      alias_production=self._alias_target("production"),
                      alias_previous=self._alias_target("previous-production"),
                      alias_candidate=self._alias_target("candidate"), alias_validated=self._alias_target("validated"))
        try:
            pointer = self.read_pointer()
            report["pointer"] = {"valid": True, "version": pointer["version"], "ledger_seq": pointer["ledger_seq"]}
        except LifecycleError as exc:
            report["pointer"] = {"valid": False, "problem": str(exc)}
        report["consistent"] = bool(ok and report["pointer"]["valid"] and report["alias_production"] == prod
                                    and report["alias_previous"] == prev)
        return report

    # ------------------------------------------------------------------ bootstrap from the frozen Phase 5 champion
    def bootstrap(self, approved_by):
        """Import the frozen, hash-verified Phase 5 primary model as version 1 (production). Read-only on the sources."""
        import joblib
        from src.model_lifecycle.training import trees_equal
        if self.ledger.entries():
            raise LifecycleError("registry already initialised")
        manifest = json.loads((self.root / "app/backend/model_loaders/frozen_manifest.json").read_text())
        rel = "models/phase5/final/peer_cohort/final_extra_trees.joblib"
        if sha256_file(self.root / rel) != manifest[rel]:
            raise LifecycleError("frozen primary model fingerprint mismatch; refusing to import")
        meta = json.loads((self.root / "models/phase5/final_model_metadata.json").read_text())
        primary = meta["peer_cohort_models"]["primary_model"]
        handoff = json.loads((self.root / "configs/registry_peer_champion.json").read_text())
        frozen = joblib.load(self.root / rel)
        if list(frozen.feature_names_in_) != self.names:
            raise LifecycleError("frozen model feature order differs from the serving contract")
        end = meta["chronological_partitions"]["combined_pretest"]["calendar_range"].split(" to ")
        version, run_id, sha = self._register(
            frozen, run_name="bootstrap-v1-frozen-phase5-champion",
            params={**primary["hyperparameters"], "source": "frozen_phase5_import",
                    "train_rows": primary["training_sample_count"], "train_start": end[0], "train_end": end[1]},
            metrics={k: v for k, v in primary["test_metrics"].items()},
            tags={"source": "frozen_phase5_import", "role": "bootstrap_champion", "cohort": "peer_cohort"},
            version_tags={"lifecycle_stage": "production", "train_start": end[0], "train_end": end[1],
                          "train_rows": primary["training_sample_count"], "reference_mae": primary["test_metrics"]["mae"],
                          "source": "frozen_phase5_import", "frozen_joblib_sha256": manifest[rel],
                          "dvc_model_md5": handoff["primary_artifact_md5"],
                          "original_registry_run_id": handoff["run_id"], "original_registry_model_id": handoff["model_id"],
                          "original_registry_uri": "models:/SolarSelect-Yield-PeerCohort@champion",
                          "dataset": "data/processed/unisolar/peer_cohort/{train,validation}.csv",
                          "seed": 42, "evaluation_basis": "Phase 5 held-out test 2022-03-01..2022-04-23 (reference values)"})
        pyfunc, raw, info = self.load_model(version)
        if not trees_equal(raw, frozen):
            raise LifecycleError("registered v1 differs from the frozen artifact; import aborted")
        self.smoke_check(version, pyfunc, info)
        self.ledger.append("BOOTSTRAPPED", version=version, actor=approved_by, previous_version=None, run_id=run_id,
                           artifact_sha256=sha, frozen_joblib_sha256=manifest[rel], fitted_trees_equal_to_frozen=len(raw.estimators_))
        self.reconcile()
        return version
