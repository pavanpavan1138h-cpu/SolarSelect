"""
SolarSelect — Roof Configuration Page
Enables users to specify rooftop parameters and inspect geometric proposal readiness.
"""

import streamlit as st
import pandas as pd

from app.frontend.components.ui import (
    render_page_header,
    render_section_header,
    render_banner,
    render_empty_state,
    render_metric_card,
    render_status_badge,
)
from app.backend.services import SolarSelectPlatformService
from src.roof_fit.exceptions import RoofFitError


def render_roof_config_page(service: SolarSelectPlatformService) -> None:
    """Renders the Roof Configuration page."""
    render_page_header(
        title="Roof Configuration",
        subtitle="Define rooftop geometry, perimeter setbacks, and panel hardware for array placement",
        breadcrumb="SolarSelect Platform / Configuration"
    )

    render_banner(
        message=(
            "Phase 7 implements a deterministic 2D row-wise strip packing heuristic operating on "
            "planar rectangular rooftops with 0.1 mm coordinate quantization. Placement proposals "
            "represent geometric feasibility only and do not constitute structural or electrical sign-off."
        ),
        variant="info",
        title="Geometric Contract"
    )

    draft = st.session_state.get("roof_spec", {})
    col_form, col_preview = st.columns([1, 1], gap="large")

    with col_form:
        render_section_header(
            title="Rooftop & Mounting Specifications",
            subtitle="Configure physical boundary dimensions and safety clearances"
        )

        roof_id = st.text_input("Roof Identifier", value=draft.get("roof_id", "ROOF-COMMERCIAL-01"))

        dim_col1, dim_col2 = st.columns(2)
        with dim_col1:
            length = st.number_input("Eave Length (m)", min_value=2.0, max_value=200.0, value=float(draft.get("length", 30.0)), step=1.0)
        with dim_col2:
            width = st.number_input("Slope Width (m)", min_value=2.0, max_value=200.0, value=float(draft.get("width", 20.0)), step=1.0)

        setback_col1, setback_col2 = st.columns(2)
        with setback_col1:
            setback = st.number_input("Perimeter Setback (m)", min_value=0.0, max_value=5.0, value=float(draft.get("perimeter_setback", .5)), step=0.1)
        with setback_col2:
            walkway = st.number_input("Inter-Row Walkway (m)", min_value=0.0, max_value=2.0, value=float(draft.get("walkway_gap", .5)), step=0.05)

        panel_ids = service.catalogue.list_panel_ids()
        selected_panel = st.selectbox(
            "Target Commercial Panel Model",
            options=panel_ids,
            index=panel_ids.index(draft.get("panel_id", panel_ids[0]))
        )

        panel_record = service.catalogue.get_panel(selected_panel)
        st.markdown(
            f"""
            <div style="font-size:0.8rem; color:#475569; background:#F8FAFC; padding:0.5rem 0.75rem; border-radius:4px; border:1px solid #E2E8F0; margin-bottom:1rem;">
                <strong>Selected Hardware:</strong> {panel_record.manufacturer} {panel_record.model} ({panel_record.rated_power_wp} Wp, {panel_record.module_efficiency_pct}% eff, {int(panel_record.length_mm)}×{int(panel_record.width_mm)} mm)
            </div>
            """,
            unsafe_allow_html=True
        )

        orientation = st.radio(
            "Orientation Selection Policy",
            options=["Automatic Optimization (Maximize Capacity)", "Forced Portrait", "Forced Landscape"],
            index={"both": 0, "portrait": 1, "landscape": 2}.get(draft.get("allowed_orientations"), 0)
        )

        run_placement = st.button("Run Phase 7 Placement Engine", type="primary", use_container_width=True)

    policy = {"Automatic Optimization (Maximize Capacity)": "both", "Forced Portrait": "portrait",
              "Forced Landscape": "landscape"}[orientation]
    spec = {"roof_id": roof_id, "length": length, "width": width, "perimeter_setback": setback,
            "walkway_gap": walkway, "allowed_orientations": policy}
    if draft and {k: v for k, v in draft.items() if k != "panel_id"} != spec:
        st.session_state.pop("roof_layout", None)
        st.session_state.pop("ranking_result", None)
    st.session_state.roof_spec = dict(spec, panel_id=selected_panel)
    if draft.get("panel_id", selected_panel) != selected_panel:
        st.session_state.pop("roof_layout", None)

    with col_preview:
        render_section_header(
            title="Spatial Geometry Preview",
            subtitle="Calculated rooftop envelope and array placement metrics"
        )

        gross_area = length * width
        usable_len = max(0.0, length - 2 * setback)
        usable_wid = max(0.0, width - 2 * setback)
        usable_area = usable_len * usable_wid

        m1, m2 = st.columns(2)
        with m1:
            render_metric_card(
                label="Gross Roof Area",
                value=f"{gross_area:.1f} m²",
                caption=f"{length:.1f} m × {width:.1f} m footprint"
            )
        with m2:
            render_metric_card(
                label="Net Usable Envelope",
                value=f"{usable_area:.1f} m²",
                caption=f"{setback:.1f} m perimeter safety buffer",
                badge_text="Quantized 0.1 mm",
                badge_variant="neutral"
            )

        if run_placement:
            st.session_state.pop("roof_layout", None)
            try:
                layout = service.roof_engine.run_dict(
                    spec,
                    panel_id=selected_panel, allowed_orientations=policy,
                )
            except RoofFitError as exc:
                st.error(f"Roof geometry could not be evaluated: {exc}")
            else:
                st.session_state.roof_layout = layout
        layout = st.session_state.get("roof_layout")
        if layout:
            st.write(f"Geometry status: {layout['feasibility_status']}")
            st.write(f"Placed {layout['panel_count']} panels; installed DC capacity: "
                     f"{layout['installed_dc_capacity_kwp']:.3f} kWp.")
            st.json(layout, expanded=False)
        else:
            render_empty_state(
                title="Interactive Layout Canvas Ready",
                description=(
                    "Click 'Run Phase 7 Placement Engine' to execute the row-wise heuristic strip packing algorithm, "
                    "generate coordinate placements, and audit whole-array physical constraints."
                ),
                badge_text="Integration Ready — Phase 7 Engine"
            )

