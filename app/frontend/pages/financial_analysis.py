"""
SolarSelect — Financial Analysis Page
Displays lifecycle cost accounting, LCOE, NPV, and payback metrics when inputs exist.
"""

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

from app.frontend.components.ui import (
    render_page_header,
    render_section_header,
    render_banner,
    render_empty_state,
    render_metric_card,
)
from app.backend.services import SolarSelectPlatformService
from app.frontend.workflows import financial_workflow


def render_financial_page(service: SolarSelectPlatformService) -> None:
    """Renders the Financial Analysis page."""
    render_page_header(
        title="Financial & LCOE Analysis",
        subtitle="Itemized CAPEX/OPEX accounting, Net Present Value, payback interpolation, and Levelized Cost of Energy",
        breadcrumb="SolarSelect Platform / Financial Analysis"
    )

    render_banner(
        message=(
            "Phase 6 Commercial Pricing Completeness is 0.00% (unpopulated per policy). "
            "No panel prices, inverter prices, or tariff structures are fabricated by the platform. "
            "Financial metrics evaluate strictly to NOT_EVALUATED_MISSING_COSTS until explicit user cost ledgers are provided."
        ),
        variant="warning",
        title="Missing Commercial Inputs"
    )

    show_demo = st.checkbox(
        "Show Synthetic Financial Layout Preview (DEMONSTRATION DATA ONLY — NOT A FINANCIAL PROJECTION)",
        value=False
    )

    if not show_demo:
        if financial_workflow(service):
            return
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            render_metric_card(
                label="Net CAPEX",
                value="— AUD",
                caption="Gross outlay less upfront subsidy",
                badge_text="Missing Pricing",
                badge_variant="neutral"
            )
        with m2:
            render_metric_card(
                label="LCOE (Net Basis)",
                value="— /kWh",
                caption="Discounted cost per kWh",
                badge_text="Not Evaluated",
                badge_variant="neutral"
            )
        with m3:
            render_metric_card(
                label="Net Present Value",
                value="— AUD",
                caption="25-Yr discounted cash flows",
                badge_text="Missing Tariffs",
                badge_variant="neutral"
            )
        with m4:
            render_metric_card(
                label="Simple Payback",
                value="— Years",
                caption="Fractional-year recovery",
                badge_text="Not Evaluated",
                badge_variant="neutral"
            )

        render_section_header(
            title="Required External Financial Inputs",
            subtitle="Status of mandatory inputs required to unlock Stage 7 financial calculations"
        )

        req_df = pd.DataFrame([
            {"Input Category": "Module Procurement Price", "Source": "Phase 6 Catalogue", "Status": "Unpopulated (Null)", "Impact": "Blocks Gross/Net CAPEX"},
            {"Input Category": "Inverter & BOS Hardware", "Source": "External Vendor Quote", "Status": "Not Supplied", "Impact": "Blocks CAPEX & Replacement Schedule"},
            {"Input Category": "Electricity Retail & Feed-in Tariffs", "Source": "User / Jurisdiction", "Status": "Not Supplied", "Impact": "Blocks NPV & Payback"},
            {"Input Category": "Discount Rate & Basis (Real/Nominal)", "Source": "User Preference", "Status": "No Implicit Default", "Impact": "Blocks Discounting & LCOE"},
        ])
        st.dataframe(req_df, use_container_width=True, hide_index=True)

    else:
        render_banner(
            message="Isolated synthetic fixture: net CAPEX $30,000, Year-1 energy 45,000 kWh, net cash flow $7,800, 0.55% annual decline and 5% discount rate. Simplified CAPEX-only LCOE excludes OPEX and replacement costs.",
            variant="warning",
            title="DEMONSTRATION MODE ACTIVE"
        )

        # Keep demonstration cards and chart on the same explicit assumptions.
        years = list(range(0, 26))
        net_capex = 30000.0
        annual_cashflows = [7800.0 * (0.9945 ** (t - 1)) for t in years[1:]]
        discounted_cashflows = [cf / (1.05 ** t) for t, cf in enumerate(annual_cashflows, 1)]
        dcf = [-net_capex]
        for cf in discounted_cashflows:
            dcf.append(dcf[-1] + cf)

        def fractional_payback(cashflows):
            remaining = net_capex
            for year, cf in enumerate(cashflows):
                if cf >= remaining:
                    return year + remaining / cf
                remaining -= cf
            return None

        simple_payback = fractional_payback(annual_cashflows)
        discounted_payback = fractional_payback(discounted_cashflows)
        discounted_energy = sum(45000.0 * (0.9945 ** (t - 1)) / (1.05 ** t) for t in years[1:])
        demo_lcoe = net_capex / discounted_energy

        m1, m2, m3, m4 = st.columns(4)
        with m1:
            render_metric_card(
                label="Demo Net CAPEX",
                value="$30,000 AUD",
                caption="Gross $35k - $5k STC subsidy",
                badge_text="Demo Value",
                badge_variant="neutral"
            )
        with m2:
            render_metric_card(
                label="Demo LCOE (Net)",
                value=f"${demo_lcoe:.3f} /kWh",
                caption="CAPEX only; 5% discount; no OPEX",
                badge_text="Demo Value",
                badge_variant="neutral"
            )
        with m3:
            render_metric_card(
                label="Demo 25-Yr NPV",
                value=f"{dcf[-1]:+,.0f} AUD",
                caption="Year-1 net cash flow: $7,800 AUD",
                badge_text="Demo Value",
                badge_variant="neutral"
            )
        with m4:
            render_metric_card(
                label="Demo Payback",
                value=f"{simple_payback:.1f} Years",
                caption=f"Discounted: {discounted_payback:.1f} Years",
                badge_text="Demo Value",
                badge_variant="neutral"
            )

        render_section_header(
            title="Cumulative Discounted Cash Flow (Demonstration Preview)",
            subtitle="Initial CAPEX enters strictly once at Year 0; annual savings accumulate over 25 years"
        )

        colors = ["#DC2626" if val < 0 else "#15803D" for val in dcf]

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=years, y=dcf, marker_color=colors, name="Cumulative DCF (AUD)"
        ))
        fig.update_layout(
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            margin=dict(l=20, r=20, t=20, b=20),
            xaxis=dict(title="Project Year", gridcolor="#F1F5F9", showline=True, linecolor="#CBD5E1"),
            yaxis=dict(title="Cumulative Discounted Cash Flow (AUD)", gridcolor="#F1F5F9", showline=True, linecolor="#CBD5E1"),
            height=360
        )
        st.plotly_chart(fig, use_container_width=True)

