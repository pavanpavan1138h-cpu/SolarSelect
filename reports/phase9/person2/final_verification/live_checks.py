"""Reproducible local collection/alert checks. All requests are explicitly SIMULATED."""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import httpx
from monitoring.data_drift import load_reference

OUT = Path(__file__).parent
API = "http://127.0.0.1:18000"
HEADERS = {"X-SolarSelect-Observation-Mode": "SIMULATED"}


def evaluate(client, source):
    response = client.post(API + "/api/v1/monitoring/drift/evaluate", json={"source": source})
    response.raise_for_status()
    return response.json()


def send(client, frame):
    completed = 0
    for offset in range(0, len(frame), 100):
        rows = [{"scenario": "historical_site_day", "features": row} for row in frame.iloc[offset:offset + 100].to_dict("records")]
        response = client.post(API + "/api/v1/predict/batch", json={"rows": rows}, headers=HEADERS)
        response.raise_for_status()
        assert len(response.json()["results"]) == len(rows)
        completed += len(rows)
    return completed


def snapshot(client):
    return {"time": datetime.now(timezone.utc).isoformat(),
        "alerts": client.get("http://127.0.0.1:9090/api/v1/alerts").json(),
        "rules": client.get("http://127.0.0.1:9090/api/v1/rules", params={"type":"alert"}).json(),
        "latest": client.get(API + "/api/v1/monitoring/drift").json(),
        "sources": client.get(API + "/api/v1/monitoring/drift/sources").json()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["seed", "snapshot", "recover"])
    args = parser.parse_args()
    reference, provenance = load_reference(ROOT)
    with httpx.Client(timeout=120) as client:
        if args.phase == "seed":
            result = {"all_request_mode":"SIMULATED", "reference":provenance}
            result["insufficient"] = evaluate(client, "recorded_live")
            assert result["insufficient"]["status"] == "INSUFFICIENT_DATA"
            result["stable_predictions"] = send(client, reference.sample(1000, random_state=2026))
            result["stable"] = evaluate(client, "recorded_simulated")
            assert result["stable"]["status"] == "STABLE"
            shifted = reference.sample(2000, random_state=2026).copy()
            shifted["lag1_temp_mean"] += 15
            result["shifted_predictions"] = send(client, shifted)
            result["shifted"] = evaluate(client, "recorded_simulated")
            assert result["shifted"]["status"] == "DRIFTED" and result["shifted"]["drifted_features"] == 1
            result["snapshot"] = snapshot(client)
            path = OUT / "collection_and_alert_start.json"
        elif args.phase == "recover":
            result = {"all_request_mode":"SIMULATED"}
            result["stable_predictions"] = send(client, reference.sample(2000, random_state=2026))
            result["recovery"] = evaluate(client, "recorded_simulated")
            assert result["recovery"]["status"] == "STABLE"
            result["snapshot"] = snapshot(client)
            path = OUT / "collection_recovery.json"
        else:
            result = snapshot(client)
            firing = [a for a in result["alerts"]["data"]["alerts"] if a["labels"].get("alertname") == "DataDriftSustained"]
            state = firing[0]["state"] if firing else "inactive"
            path = OUT / ("alert_" + state + ".json")
            print("DataDriftSustained:", state)
        path.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        print(path.name)


if __name__ == "__main__":
    main()
