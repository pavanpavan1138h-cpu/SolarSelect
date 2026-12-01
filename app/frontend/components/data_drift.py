"""Data Drift section in the existing MLOps Centre; aggregate displays only."""
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.backend.workflows import WorkflowError
from monitoring.data_drift import SOURCES


def distribution_plot(feature, result):
    distribution = result["distribution"]
    fig = go.Figure()
    for label, key, color in (("Reference", "reference", "#2563eb"), ("Current", "current", "#d97706")):
        fig.add_bar(name=label, x=distribution["bins"], y=distribution[key], marker_color=color)
    fig.update_layout(title=f"{feature}: {result['status']}", barmode="group", height=360,
                      xaxis_title="Reference quantile bins (including tails)", yaxis_title="Fraction of valid observations")
    return fig


def render_data_drift(service):
    st.subheader("Data Drift")
    st.caption("All 29 model inputs; approved reference: train + validation, 5,328 fit rows. Persisted sources use the latest 2,000 successful predictions within 7 days, separated by traffic mode.")
    source = st.selectbox("Drift evaluation dataset", list(SOURCES), format_func=SOURCES.get, key="drift_source")
    st.info("LIVE inputs require operator-declared live collection. Historical/offline and simulated inputs stay separate. A live source with fewer than 100 observations is INSUFFICIENT_DATA; simulations never establish production validation.")
    if st.button("Evaluate data drift", type="primary"):
        st.session_state.pop("data_drift_result", None)
        try:
            with st.spinner("Comparing approved model input distributions…"):
                st.session_state.data_drift_result = service.api("/api/v1/monitoring/drift/evaluate", {"source": source})
                r = st.session_state.data_drift_result
                recent = st.session_state.get("drift_recent_evaluations", [])
                recent.append({"Dataset": r["current_provenance"]["label"], "Mode": r.get("data_mode", "HISTORICAL_OFFLINE"),
                    "Status": r["status"], "Drifted features": r["drifted_features"], "Rows": r["current_rows"], "Evaluated (UTC)": r["evaluated_at"]})
                st.session_state.drift_recent_evaluations = recent[-6:]
        except WorkflowError as exc:
            st.error(str(exc))
    report = st.session_state.get("data_drift_result")
    if report is None:
        st.caption("NOT_EVALUATED — select a dataset and evaluate.")
        return
    label = report["current_provenance"]["label"]
    st.write("Evaluated dataset: " + label)
    st.write("Overall evaluation: **" + report["status"] + "**")
    st.caption("Data mode: " + report.get("data_mode", "HISTORICAL_OFFLINE"))
    a, b, c, d = st.columns(4)
    a.metric("Overall drift status", report["status"])
    b.metric("Monitored features", report["monitored_features"])
    c.metric("Drifted features", report["drifted_features"])
    d.metric("Valid observations per feature (minimum)", report["valid_observations"])
    st.caption("Last evaluation (UTC): " + report["evaluated_at"])
    if report["status"] in ("INVALID_DATA", "INSUFFICIENT_DATA"):
        st.warning("No stable-data conclusion: supply at least 100 valid observations per feature, with all 29 required numeric columns and no missing/invalid values.")
    elif report["status"] == "DRIFTED":
        st.warning("Input distributions changed. Seasonal drift can be expected; this does not establish degraded prediction accuracy.")
    else:
        st.success("STABLE — no feature exceeds both decision thresholds in this evaluation.")
    recent = st.session_state.get("drift_recent_evaluations", [])
    if recent:
        st.write("Recent evaluations in this session")
        st.dataframe(pd.DataFrame(recent), hide_index=True, use_container_width=True)
    rows = []
    for name, f in report["features"].items():
        rows.append({"Feature": name, "Status": f["status"], "Type": f["type"], "ECDF score": f["score"],
            "Decision threshold": f["threshold"], "Method": f["method"],
            "Reference valid": f["reference"]["valid"], "Current valid": f["current"]["valid"],
            "Reference missing %": 100 * f["reference"]["missing_rate"],
            "Reference invalid %": 100 * f["reference"]["invalid_rate"],
            "Current missing %": 100 * f["current"]["missing_rate"],
            "Current invalid %": 100 * f["current"]["invalid_rate"]})
    frame = pd.DataFrame(rows)
    styled = frame.style.apply(lambda row: ["background-color: #fef3c7" if row.Status == "DRIFTED" else
        "background-color: #fee2e2" if row.Status in ("INVALID_DATA", "INSUFFICIENT_DATA") else "" for _ in row], axis=1)
    st.dataframe(styled, hide_index=True, use_container_width=True)
    feature = st.selectbox("Feature distribution", list(report["features"]), key="drift_feature")
    st.plotly_chart(distribution_plot(feature, report["features"][feature]), use_container_width=True, key="drift_distribution")
    with st.expander("Drift methodology and dataset provenance"):
        st.json({k: report[k] for k in ("policy", "reference_provenance", "current_provenance", "schema")})
    st.download_button("Download aggregate drift report", json.dumps(report, indent=2, allow_nan=False),
                       "data_drift_report.json", "application/json")
