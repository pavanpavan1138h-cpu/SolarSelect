"""Fixtures for Person 3 retraining/versioning tests. Every registry lives in a pytest temp directory;
no existing project file is written."""
import copy
import os
import tempfile

import pandas as pd
import pytest

from app.backend.core.config import REPOSITORY_ROOT
from src.model_lifecycle import dataset as ds
from src.model_lifecycle.policy import load_policy
from src.model_lifecycle.registry import LifecycleRegistry

ROOT = REPOSITORY_ROOT
SMALL_FOREST = {"n_estimators": 10, "max_depth": 8, "min_samples_split": 2, "min_samples_leaf": 1,
                "max_features": 0.8, "n_jobs": -1}


def merged(policy, **sections):
    """Deep copy of the policy with per-section overrides, e.g. merged(p, acceptance={'max_abs_bias': 0.0})."""
    out = copy.deepcopy(policy)
    for section, values in sections.items():
        out[section].update(values)
    return out


@pytest.fixture(scope="session")
def policy_bundle():
    return load_policy(ROOT)


@pytest.fixture(scope="session")
def policy(policy_bundle):
    return policy_bundle[0]


@pytest.fixture(scope="session")
def policy_sha(policy_bundle):
    return policy_bundle[1]


@pytest.fixture(scope="session")
def frame(policy):
    return ds.load_features_frame(ROOT, policy)[0]


@pytest.fixture(scope="session")
def names():
    return ds.contract_features()


@pytest.fixture(scope="session")
def champion_meta():
    return {"version": "1", "train_end": "2022-02-28", "train_rows": 5328, "reference_mae": 0.905}


@pytest.fixture(scope="session")
def frozen_model():
    import joblib
    return joblib.load(ROOT / "models/phase5/final/peer_cohort/final_extra_trees.joblib")


@pytest.fixture
def fresh_registry(tmp_path, policy):
    """A newly bootstrapped registry (v1 = frozen champion), private to one test."""
    reg = LifecycleRegistry(ROOT, policy, tmp_path / "registry")
    reg.bootstrap("pytest-bootstrap")
    return reg


@pytest.fixture(scope="session")
def small_policy(policy):
    return merged(policy, training={"hyperparameters": SMALL_FOREST})


@pytest.fixture(scope="session", autouse=True)
def _isolated_observation_store():
    """API calls record inputs to a SQLite file; keep that out of the project tree during these tests."""
    with tempfile.TemporaryDirectory() as d:
        os.environ["SOLARSELECT_OBSERVATION_DB"] = os.path.join(d, "obs.sqlite3")
        yield
        os.environ.pop("SOLARSELECT_OBSERVATION_DB", None)
