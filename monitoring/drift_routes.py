"""Bounded manual evaluations; no client-selected paths or raw input endpoint."""
import threading
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.backend.core.errors import APIError
from monitoring.data_drift import SOURCES, approved_evaluation, publish_metrics
from monitoring.metrics import REGISTRY
from monitoring.observations import ObservationStore

router = APIRouter(prefix="/api/v1/monitoring/drift", tags=["monitoring"], include_in_schema=False)


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["heldout", "validation", "calibration_stable", "calibration_shifted", "calibration_invalid", "live_window",
                    "recorded_live", "recorded_historical", "recorded_simulated"]


def install_drift(app):
    app.state.drift_lock = threading.Lock()
    app.state.drift_report = None
    app.state.observation_store = ObservationStore(app.state.settings.observation_db or app.state.settings.root / ".person2-local/observations.sqlite3")
    app.include_router(router)


@router.get("/sources")
def sources(request: Request):
    counts = request.app.state.observation_store.counts()
    return {"sources": SOURCES, "mode": "manual", "observation_counts": counts,
            "production_observations_available": counts["LIVE"] > 0, "production_origin_independently_verified": False}


@router.get("")
def latest(request: Request):
    return {"status": "NOT_EVALUATED"} if request.app.state.drift_report is None else request.app.state.drift_report


@router.post("/evaluate")
def run_evaluation(body: EvaluationRequest, request: Request):
    state = request.app.state
    if not state.drift_lock.acquire(blocking=False):
        raise APIError(409, "DRIFT_EVALUATION_BUSY", "A drift evaluation is already running; retry shortly.")
    REGISTRY.init_counter("solarselect_data_drift_evaluation_failures_total")
    try:
        provider = getattr(state, "provider", None)
        report = approved_evaluation(state.settings.root, body.source, getattr(provider, "window", None),
                                     observation_store=state.observation_store)
        publish_metrics(report, REGISTRY)
        state.drift_report = report
        return report
    except Exception:
        REGISTRY.inc("solarselect_data_drift_evaluation_failures_total")
        raise APIError(503, "DRIFT_EVALUATION_FAILED", "Approved drift data or contract unavailable. Last successful result is retained; retry after repair.") from None
    finally:
        state.drift_lock.release()
