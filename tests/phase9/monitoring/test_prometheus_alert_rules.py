"""Prometheus alert-rule file: consistency with alert_rules.json plus promtool validation and unit tests.

promtool runs through the pinned Prometheus image and is skipped when the Docker daemon is unavailable.
Evaluation by Prometheus is verified here; Alertmanager / notification delivery is not configured or tested.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
CONFIGS = ROOT / "monitoring/configs"
RULES = CONFIGS / "prometheus_alert_rules.yml"
IMAGE = "prom/prometheus:v2.55.1"
PYTHON_ONLY = {"FeatureDriftAlert", "PerformanceDegradation"}   # PSI/MAE are not Prometheus series
PROMETHEUS_ONLY = {"ApiDown", "DataDriftSustained", "GovernanceAuditPersistenceFailure", "GovernanceAuditIntegrityFailure"}


def prom_rules():
    doc = yaml.safe_load(RULES.read_text())
    return {r["alert"]: r for g in doc["groups"] for r in g["rules"]}


def json_rules():
    return {r["name"]: r for r in json.loads((CONFIGS / "alert_rules.json").read_text())["rules"]}


def test_rule_sets_are_consistent_between_json_and_prometheus():
    p, j = prom_rules(), json_rules()
    assert set(p) == (set(j) - PYTHON_ONLY) | PROMETHEUS_ONLY
    assert PYTHON_ONLY <= set(j) and not (PYTHON_ONLY & set(p))
    for name in set(p) & set(j):
        assert p[name]["labels"]["severity"] == j[name]["severity"], name


def test_prometheus_thresholds_match_json_thresholds():
    p, j = prom_rules(), json_rules()
    assert "> 0.01" in p["High5xxRate"]["expr"] and j["High5xxRate"]["threshold"] == 0.01
    assert "> 500" in p["PredictLatencyP95High"]["expr"] and j["PredictLatencyP95High"]["threshold"] == 500
    assert "> 0.2" in p["InputRejectionSpike"]["expr"] and j["InputRejectionSpike"]["threshold"] == 0.2
    assert "< 1" in p["ModelNotLoaded"]["expr"] and j["ModelNotLoaded"]["threshold"] == 1
    for name in ("High5xxRate", "PredictLatencyP95High", "InputRejectionSpike"):
        floor = j[name]["min_requests"]
        assert f">= {floor}" in p[name]["expr"], f"{name} traffic floor {floor} missing from PromQL"
    for name in ("InferenceFailures", "NonFinitePrediction", "GovernanceRejections"):
        assert "> 0" in p[name]["expr"] and j[name]["threshold"] == 0


def test_every_prometheus_rule_has_labels_annotations_runbook_and_real_metrics():
    from monitoring.instrumentation import DEFAULT_METRIC_DEFINITIONS
    known = set()
    for n, t, _ in DEFAULT_METRIC_DEFINITIONS:
        known |= {n, f"{n}_bucket", f"{n}_sum", f"{n}_count"} if t == "histogram" else {n}
    runbook = (ROOT / "monitoring/RUNBOOK.md").read_text().lower()
    for name, rule in prom_rules().items():
        assert rule["labels"]["severity"] in ("critical", "warning", "info") and rule["labels"]["component"]
        for key in ("summary", "description", "runbook"):
            assert rule["annotations"].get(key), f"{name} missing {key}"
        anchor = rule["annotations"]["runbook"].split("#")[1]
        assert anchor == name.lower() and f"## {name.lower()}" in runbook, f"{name} has no RUNBOOK section"
        assert rule["expr"].strip()
        for metric in set(re.findall(r"solarselect_[a-z0-9_]+", rule["expr"])):
            assert metric in known, f"{name} references unknown metric {metric}"


def test_prometheus_loads_rule_file_and_compose_mounts_it():
    prom = yaml.safe_load((CONFIGS / "prometheus.yml").read_text())
    assert prom["rule_files"] == ["/etc/prometheus/alert_rules.yml"]
    assert "alerting" not in prom, "Alertmanager must not be claimed until it is actually configured"
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    assert "./monitoring/configs/prometheus_alert_rules.yml:/etc/prometheus/alert_rules.yml:ro" in compose["services"]["prometheus"]["volumes"]
    assert "alertmanager" not in compose["services"]


def _docker_ok():
    return bool(shutil.which("docker")) and subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def _promtool(*args, extra_mounts=()):
    cmd = ["docker", "run", "--rm", "--entrypoint", "promtool", "-v", f"{CONFIGS}:/cfg:ro", *extra_mounts, IMAGE, *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


@pytest.mark.skipif(not _docker_ok(), reason="Docker daemon not available")
def test_promtool_check_rules():
    r = _promtool("check", "rules", "/cfg/prometheus_alert_rules.yml")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "11 rules found" in r.stdout + r.stderr


@pytest.mark.skipif(not _docker_ok(), reason="Docker daemon not available")
def test_promtool_check_config_with_rule_file():
    mounts = ("-v", f"{CONFIGS / 'prometheus.yml'}:/etc/prometheus/prometheus.yml:ro",
              "-v", f"{RULES}:/etc/prometheus/alert_rules.yml:ro")
    r = _promtool("check", "config", "/etc/prometheus/prometheus.yml", extra_mounts=mounts)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(not _docker_ok(), reason="Docker daemon not available")
def test_promtool_alert_unit_tests_pass():
    r = _promtool("test", "rules", "/cfg/prometheus_alert_rules_test.yml")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SUCCESS" in r.stdout + r.stderr
