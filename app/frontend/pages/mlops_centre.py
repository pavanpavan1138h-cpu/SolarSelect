"""
SolarSelect — Model & MLOps Centre Page
Displays verified model architecture, 29-feature schema, evaluation metrics, and provenance.
"""

import streamlit as st
import pandas as pd
import json

from app.frontend.components.ui import (
    render_page_header,
    render_section_header,
    render_banner,
    render_metric_card,
    render_empty_state,
)
from app.backend.services import SolarSelectPlatformService
from app.frontend.workflows import live_mlops_workflow


def render_mlops_page(service: SolarSelectPlatformService) -> None:
    """Renders the Model & MLOps Centre page."""
    render_page_header(
        title="Model & MLOps Centre",
        subtitle="Layer A model architecture, 29-feature feature space, held-out test evaluation, and model provenance",
        breadcrumb="SolarSelect Platform / MLOps Centre"
    )

    render_banner(
        message=(
            "Model Evaluation Integrity: The test partition (March 1–April 23, 2022) was quarantined "
            "until a single held-out test evaluation. The primary Peer Cohort model is Tuned ExtraTreesRegressor, "
            "achieving positive R² (+0.2580) and outperforming the persistence baseline. Only authentic artifacts are reported."
        ),
        variant="info",
        title="Model Provenance"
    )

    # Primary Model Metrics
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_metric_card(
            label="Primary Model",
            value="ExtraTrees",
            caption="Tuned ExtraTreesRegressor",
            badge_text="ACCEPTED",
            badge_variant="success"
        )
    with m2:
        render_metric_card(
            label="Test Set MAE",
            value="0.9050",
            caption="kWh/kWp/day (30.85% of mean)",
            badge_text="Beats Baseline",
            badge_variant="success"
        )
    with m3:
        render_metric_card(
            label="Test Set R²",
            value="+0.2580",
            caption="Unseen autumn season",
            badge_text="Peer Cohort",
            badge_variant="success"
        )
    with m4:
        render_metric_card(
            label="Feature Space",
            value="29 Features",
            caption="Temporal, solar, weather, lags",
            badge_text="29-Feature Contract",
            badge_variant="neutral"
        )

    # Chronological Partitioning Breakdown
    render_section_header(
        title="Chronological Dataset Partitions (UNISOLAR Peer Cohort)",
        subtitle="Held-out dates are separate; training-fold imputation requires separate leakage review."
    )

    part_df = pd.DataFrame([
        {"Partition": "Training Split", "Calendar Window": "2021-05-01 to 2021-12-31", "Active Dates": 234, "Peer Samples": "4,383", "Role": "Hyperparameter optimization"},
        {"Partition": "Validation Split", "Calendar Window": "2022-01-01 to 2022-02-28", "Active Dates": 58, "Peer Samples": "945", "Role": "Model selection & blending"},
        {"Partition": "Combined Pretest", "Calendar Window": "2021-05-01 to 2022-02-28", "Active Dates": 292, "Peer Samples": "5,328", "Role": "Final model fit before test"},
        {"Partition": "Held-Out Test Set", "Calendar Window": "2022-03-01 to 2022-04-23", "Active Dates": 53, "Peer Samples": "1,128", "Role": "Single final evaluation"},
    ])
    st.dataframe(part_df, use_container_width=True, hide_index=True)

    # Predictive 29-Feature Schema
    render_section_header(
        title="Authoritative 29-Feature Model Input Space",
        subtitle="Exact feature order required by Phase 5 frozen scikit-learn model artifacts"
    )

    feature_categories = [
        {"Category": "Capacity & Geometry", "Features": "kWp (Candidate installed DC capacity), lat, Lon"},
        {"Category": "Calendar & Temporal", "Features": "day_of_year, month, day_of_week, is_weekend, sin_doy, cos_doy, sin_month, cos_month"},
        {"Category": "Solar Geometry & Irradiance", "Features": "solar_declination_deg, solar_noon_elevation_deg, solar_noon_zenith_deg, daylight_hours, extraterrestrial_radiation_h0"},
        {"Category": "Yield Lags & Rolling Statistics", "Features": "has_valid_lag1, lag1_daily_yield, lag2_daily_yield, lag7_daily_yield, rolling_mean_7d_yield, rolling_std_7d_yield, rolling_mean_14d_yield, rolling_mean_30d_yield"},
        {"Category": "Lagged Meteorological Weather", "Features": "lag1_temp_mean, lag1_temp_max, lag1_temp_min, lag1_temp_range, lag1_rh_mean"}
    ]
    st.dataframe(pd.DataFrame(feature_categories), use_container_width=True, hide_index=True)

    # MLflow & DVC Tracking Architecture Placeholder
    render_section_header(
        title="MLOps Lifecycle & Registry Integration",
        subtitle="Tracking backend, model registry, and dataset versioning infrastructure"
    )

    render_empty_state(
        title="MLflow & DVC Remote Tracking (Phase 9 Integration)",
        description=(
            "The metrics above are a static reference view of the approved Phase 5 evaluation. "
            "FastAPI frozen and registered model serving is available separately. "
            "Live registry records, model status and monitoring connectivity are queried below. "
            "Historical evaluation charts are not recomputed or presented as live drift measurements."
        ),
        badge_text="Reference Metrics / Live Services Below"
    )
    live_mlops_workflow(service)
    from app.frontend.components.data_drift import render_data_drift
    render_data_drift(service)
    from app.frontend.components.governance import render_governance
    render_governance()
