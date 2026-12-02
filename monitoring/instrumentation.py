"""Wires the registry into the FastAPI app without touching model arithmetic or validation semantics."""
import math
import time
from starlette.responses import PlainTextResponse
from monitoring.metrics import REGISTRY
from monitoring.drift import FeatureWindow

PREDICTION_VALUE_BUCKETS = (-1, 0, 1, 2, 3, 4, 5, 7.5, 10)
GOVERNANCE_REJECTION_CODES = ("PREDICTION_PENDING_LAG_POLICY", "MODEL_VARIANT_NOT_ENABLED", "UNSUPPORTED_GEOGRAPHY")
INPUT_REJECTION_CODES = ("VALIDATION_ERROR", "INVALID_MODEL_INPUT", "INVALID_ROOF_INPUT")

DEFAULT_METRIC_DEFINITIONS = (
    ("solarselect_release_rejections_total", "counter", "Controlled release authorization failures by bounded code."),
    ("solarselect_governance_audit_failures_total", "counter", "Governance audit persistence failures."),
    ("solarselect_governance_audit_intact", "gauge", "Private audit integrity at last governance-summary read."),
    ("solarselect_release_authorization_configured", "gauge", "Release roster and policy review configured; not version approval."),
    ("solarselect_data_drift_mode", "gauge", "Latest evaluation data mode, one-hot bounded labels; LIVE requires operator traffic classification."),
    ("solarselect_observations_recorded_total", "counter", "Successfully persisted validated inference rows by bounded traffic mode."),
    ("solarselect_observation_failures_total", "counter", "Best-effort observation writes that failed without failing predictions."),
    ("solarselect_data_drift_status", "gauge", "Latest manual drift evaluation status, one-hot bounded status labels; absent before evaluation."),
    ("solarselect_data_drift_drifted_features", "gauge", "Number of inputs exceeding both drift decision thresholds in latest manual evaluation."),
    ("solarselect_data_drift_valid_observations", "gauge", "Minimum valid observations over monitored inputs in latest manual evaluation."),
    ("solarselect_data_drift_last_evaluation_timestamp_seconds", "gauge", "Unix timestamp of last completed manual drift evaluation; quality failures remain explicit in status."),
    ("solarselect_data_drift_evaluation_failures_total", "counter", "Failed manual drift evaluations; previous completed result is retained."),
    ("solarselect_http_requests_total", "counter", "Total HTTP requests handled by the SolarSelect API, partitioned by route template, method, and status class."),
    ("solarselect_http_request_duration_ms", "histogram", "HTTP request latency in milliseconds by route template."),
    ("solarselect_api_errors_total", "counter", "Total API error responses partitioned by bounded error code."),
    ("solarselect_governance_rejections_total", "counter", "Total policy and governance rejections partitioned by error code."),
    ("solarselect_input_rejections_total", "counter", "Total client input validation rejections partitioned by error code."),
    ("solarselect_model_loaded", "gauge", "Model readiness state: 1 when the inference provider is loaded and ready, 0 otherwise."),
    ("solarselect_model_info", "gauge", "Constant 1 info metric identifying the loaded model provenance and schema fingerprint."),
    ("solarselect_inferences_total", "counter", "Total individual row predictions completed by model variant."),
    ("solarselect_inference_failures_total", "counter", "Total model inference exceptions raised by model variant."),
    ("solarselect_inference_latency_ms", "histogram", "Model predict() execution latency in milliseconds by model variant."),
    ("solarselect_prediction_value", "histogram", "Distribution of finite predicted daily specific yields (kWh/kWp/day) by model variant."),
    ("solarselect_nonfinite_predictions_total", "counter", "Total non-finite (NaN or Inf) prediction outputs detected by model variant."),
    ("solarselect_negative_predictions_total", "counter", "Total negative predicted specific yield values flagged by model variant."),
)


def register_default_metrics(registry=REGISTRY):
    for name, metric_type, help_text in DEFAULT_METRIC_DEFINITIONS:
        registry.register_metric(name, metric_type, help_text)


register_default_metrics(REGISTRY)


def status_class(code):
    return f"{code // 100}xx"


class MonitoredProvider:
    """Transparent wrapper: delegates everything; records inference health and distributions."""
    def __init__(self, inner, registry=REGISTRY, window=None):
        self._inner, self._r = inner, registry
        self.window = window if window is not None else FeatureWindow()
        register_default_metrics(registry)
        primary_variant = next(iter(_variants()))
        try:
            info = inner.get_provenance(primary_variant)
            registry.set_info(
                "solarselect_model_info",
                **{
                    k: ("" if info.get(k) is None else str(info.get(k)))
                    for k in (
                        "model_name",
                        "source",
                        "model_variant",
                        "registered_version",
                        "primary_artifact_fingerprint",
                        "feature_schema_fingerprint",
                    )
                },
            )
        except Exception:                      # model identity is best-effort; never block serving
            registry.set_info("solarselect_model_info", model_name="unknown")
        registry.set_gauge("solarselect_model_loaded", 1.0 if inner.is_ready() else 0.0)
        for counter_name in (
            "solarselect_inferences_total",
            "solarselect_inference_failures_total",
            "solarselect_nonfinite_predictions_total",
            "solarselect_negative_predictions_total",
        ):
            registry.init_counter(counter_name, variant=primary_variant.value)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def is_ready(self):
        ready = self._inner.is_ready()
        self._r.set_gauge("solarselect_model_loaded", 1.0 if ready else 0.0)
        return ready

    def validate_features(self, rows):
        frame = self._inner.validate_features(rows)
        self.window.add(frame)                 # aggregate only; rows are not retained beyond the bounded window
        return frame

    def predict(self, rows, variant):
        t0 = time.perf_counter()
        try:
            out = self._inner.predict(rows, variant)
        except Exception:
            self._r.inc("solarselect_inference_failures_total", variant=variant.value)
            raise
        self._r.observe("solarselect_inference_latency_ms", (time.perf_counter() - t0) * 1000, variant=variant.value)
        count = len(out) if hasattr(out, "__len__") and len(out) > 0 else 1
        self._r.inc("solarselect_inferences_total", value=count, variant=variant.value)
        for v in out:
            fv = float(v)
            if not math.isfinite(fv):
                self._r.inc("solarselect_nonfinite_predictions_total", variant=variant.value)
            else:
                self._r.observe("solarselect_prediction_value", fv, buckets=PREDICTION_VALUE_BUCKETS, variant=variant.value)
                if fv < 0:
                    self._r.inc("solarselect_negative_predictions_total", variant=variant.value)
        return out


def _variants():
    from src.energy_economics.types import ModelVariant
    return [ModelVariant.PRIMARY_EXTRA_TREES]


def monitored_factory(factory, registry=REGISTRY):
    def build(settings):
        register_default_metrics(registry)
        try:
            provider = factory(settings)
        except Exception:
            registry.set_gauge("solarselect_model_loaded", 0.0)
            registry.set_info(
                "solarselect_model_info",
                model_name="unavailable",
                source=getattr(settings, "model_source", "unknown"),
                model_variant="",
                registered_version="",
                primary_artifact_fingerprint="",
                feature_schema_fingerprint="",
            )
            raise
        return MonitoredProvider(provider, registry)
    return build


def install_http_monitoring(app, registry=REGISTRY):
    """Adds request metrics middleware and a hidden /metrics endpoint (excluded from OpenAPI)."""
    register_default_metrics(registry)
    # Bounded vocabularies are exported at 0 from startup so the first rejection is visible to
    # Prometheus rate()/increase() (a counter that first appears with value 1 yields increase 0).
    for code in GOVERNANCE_REJECTION_CODES:
        registry.init_counter("solarselect_governance_rejections_total", code=code)
    for code in INPUT_REJECTION_CODES:
        registry.init_counter("solarselect_input_rejections_total", code=code)

    @app.middleware("http")
    async def metrics_middleware(request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            route = getattr(request.scope.get("route"), "path", "unmatched")
            ms = (time.perf_counter() - start) * 1000
            registry.inc("solarselect_http_requests_total", route=route, method=request.method, status="5xx")
            registry.observe("solarselect_http_request_duration_ms", ms, route=route)
            registry.inc("solarselect_api_errors_total", code="INTERNAL_ERROR")
            raise
        route = getattr(request.scope.get("route"), "path", "unmatched")
        ms = (time.perf_counter() - start) * 1000
        registry.inc("solarselect_http_requests_total", route=route, method=request.method, status=status_class(response.status_code))
        registry.observe("solarselect_http_request_duration_ms", ms, route=route)
        code = getattr(request.state, "error_code", None)
        if code:
            registry.inc("solarselect_api_errors_total", code=code)
            if code in GOVERNANCE_REJECTION_CODES:
                registry.inc("solarselect_governance_rejections_total", code=code)
            if code in INPUT_REJECTION_CODES:
                registry.inc("solarselect_input_rejections_total", code=code)
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return PlainTextResponse(
            registry.render_prometheus(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
