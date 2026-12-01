"""Interactive inputs and results for the existing engineering service layer."""
import os
from datetime import datetime, timezone

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.backend.workflows import WorkflowError
from src.energy_economics.exceptions import Phase8Error
from src.roof_fit.exceptions import RoofFitError

INPUT_ERRORS = (WorkflowError, Phase8Error, RoofFitError, ValueError, TypeError)


def historical_workflow(service):
    st.subheader("Historical site prediction")
    st.caption("Uses original held-out feature rows and the running FastAPI model. No historical lag values are invented. The selected period is not extrapolated to a year.")
    try:
        data = service.historical_data()
    except (OSError, ValueError):
        st.error("Approved held-out historical data is unavailable.")
        return False
    site = st.selectbox("Historical site", sorted(data.SiteKey.unique().tolist()))
    site_data = data[data.SiteKey == site]
    dates = pd.to_datetime(site_data.Date).dt.date
    with st.form("historical_prediction"):
        period = st.date_input("Historical period", value=(dates.min(), dates.max()),
                               min_value=dates.min(), max_value=dates.max())
        variant = st.selectbox("Model variant", ["primary_extra_trees", "fallback_blend_50_50"])
        submitted = st.form_submit_button("Predict historical period", type="primary")
    if submitted:
        st.session_state.pop("historical_result", None)
        try:
            if len(period) != 2:
                raise WorkflowError("Select both start and end dates.")
            result = service.predict_history(site, *period, variant)
            result["selection"] = (site, str(period[0]), str(period[1]), variant)
            st.session_state.historical_result = result
        except INPUT_ERRORS as exc:
            st.error(str(exc))
    result = st.session_state.get("historical_result")
    if result is None:
        return False
    frame = result["rows"]
    st.caption("Last calculated selection: " + " / ".join(map(str, result["selection"])))
    a, b, c = st.columns(3)
    a.metric("Predicted period energy", f"{frame['Predicted energy (kWh/day)'].sum():,.3f} kWh")
    b.metric("Observed period energy", f"{frame['Observed energy (kWh/day)'].sum():,.3f} kWh")
    c.metric("Period MAE", f"{(frame['Predicted yield (kWh/kWp/day)'] - frame['Observed yield (kWh/kWp/day)']).abs().mean():.6f}", help="kWh/kWp/day")
    st.write("Model source:", result["model"]["source"], "| Energy basis:", result["energy_basis"])
    fig = go.Figure()
    for column in ["Predicted yield (kWh/kWp/day)", "Observed yield (kWh/kWp/day)"]:
        fig.add_trace(go.Scatter(x=frame.Date, y=frame[column], name=column, mode="lines+markers"))
    fig.update_layout(xaxis_title="Historical date", yaxis_title="kWh/kWp/day", height=360)
    st.plotly_chart(fig, key="historical_yield_chart", use_container_width=True)
    st.dataframe(frame, hide_index=True, use_container_width=True)
    st.download_button("Download historical predictions", frame.to_csv(index=False), "historical_predictions.csv", "text/csv")
    with st.expander("Prediction provenance"):
        st.json({"model": result["model"], "request_ids": result["request_ids"]})
    return True


def financial_workflow(service):
    st.subheader("Calculate a financial scenario")
    st.caption("Supply your own annual energy reference and quoted costs. A single historical day or partial period is never scaled into an annual forecast. All amounts use the selected currency; results remain scenario-based and the metering basis unverified.")
    saved = st.session_state.get("financial_draft", {})
    def percent(key):
        return None if saved.get(key) is None else 100 * saved[key]
    with st.form("financial_inputs"):
        a, b, c = st.columns(3)
        with a:
            annual = st.number_input("Annual energy reference (kWh)", min_value=0.0, value=saved.get("annual_energy"))
            panels = st.number_input("Panel cost total", min_value=0.0, value=saved.get("panel_cost"))
            inverter = st.number_input("Inverter cost total", min_value=0.0, value=saved.get("inverter_cost"))
            other = st.number_input("Other installation CAPEX", min_value=0.0, value=saved.get("other_capex"))
            subsidy = st.number_input("Upfront subsidy", min_value=0.0, value=saved.get("subsidy", 0.0))
        with b:
            opex = st.number_input("Annual operating cost", min_value=0.0, value=saved.get("annual_opex"))
            purchase = st.number_input("Purchase tariff per kWh", min_value=0.0, value=saved.get("purchase_tariff"), format="%.4f")
            export = st.number_input("Export tariff per kWh", min_value=0.0, value=saved.get("export_tariff"), format="%.4f")
            self_use = st.number_input("Self consumption (%)", min_value=0.0, max_value=100.0, value=percent("self_consumption_ratio"))
            source = st.text_input("Quotation / assumption source", value=saved.get("quote_source", ""))
        with c:
            currencies = ["AUD", "INR", "USD", "EUR", "GBP"]
            currency = st.selectbox("Currency", currencies, index=currencies.index(saved.get("currency", "AUD")))
            basis = st.selectbox("Rate basis", ["real", "nominal"], index=["real", "nominal"].index(saved["rate_basis"]) if saved.get("rate_basis") in ("real", "nominal") else None)
            discount = st.number_input("Discount rate (%)", min_value=0.0, value=percent("discount_rate"))
            degradation = st.number_input("Annual degradation (%)", min_value=0.0, max_value=99.0, value=percent("degradation_rate"))
            years = st.number_input("Project lifetime (years)", min_value=1, max_value=40, value=saved.get("years", 25))
        submitted = st.form_submit_button("Calculate financials", type="primary")
    if submitted:
        st.session_state.pop("financial_result", None)
        st.session_state.pop("ranking_result", None)
        try:
            p = dict(annual_energy=annual, panel_cost=panels, inverter_cost=inverter, other_capex=other,
                     subsidy=subsidy, annual_opex=opex, purchase_tariff=purchase, export_tariff=export,
                     self_consumption_ratio=None if self_use is None else self_use / 100,
                     discount_rate=None if discount is None else discount / 100,
                     degradation_rate=None if degradation is None else degradation / 100,
                     currency=currency, rate_basis=basis, years=years, quote_source=source)
            st.session_state.financial_draft = p
            st.session_state.financial_result = service.calculate_financials(p)
        except INPUT_ERRORS as exc:
            st.error(str(exc))
    calculated = st.session_state.get("financial_result")
    if calculated is None:
        return False
    result = calculated["financials"]
    st.success("Calculated from your submitted inputs - SCENARIO_BASED_UNVALIDATED")
    a, b, c, d = st.columns(4)
    a.metric("Calculated net CAPEX", f"{result['c_net']:,.2f} {result['currency']}")
    b.metric("Calculated NPV", f"{result['npv']:,.2f} {result['currency']}")
    c.metric("Calculated LCOE", f"{result['lcoe_per_kwh']:.6f} {result['currency']}/kWh")
    payback = result["simple_payback_years"]
    d.metric("Calculated simple payback", "Not achieved" if payback is None else f"{payback:.3f} years")
    discounted = result["discounted_payback_years"]
    st.write("Discounted payback:", "Not achieved" if discounted is None else f"{discounted:.3f} years")
    ledger = pd.DataFrame(result["cash_flows"])
    fig = go.Figure(go.Bar(x=[0] + ledger.operating_year.tolist(),
                          y=[-result["c_net"]] + ledger.cumulative_discounted_cash_flow.tolist(),
                          name="Cumulative discounted cash flow"))
    fig.update_layout(xaxis_title="Operating year", yaxis_title=result["currency"], height=360)
    st.plotly_chart(fig, key="calculated_cashflows", use_container_width=True)
    st.dataframe(ledger, hide_index=True, use_container_width=True)
    st.download_button("Download calculated cash flows", ledger.to_csv(index=False), "cash_flows.csv", "text/csv")
    with st.expander("Submitted financial assumptions"):
        st.json(calculated["parameters"])
    return True


def recommendation_workflow(service):
    st.subheader("Rank quoted panel scenarios")
    st.caption("Real placement, cost, electrical, Pareto and weighted-ranking engines evaluate your inputs. Annual yield is an explicit scenario assumption, not a prospective Phase 5 forecast or installation approval. Unevaluated gates cannot pass.")
    roof = st.session_state.get("roof_spec")
    financial = st.session_state.get("financial_result")
    if roof is None or financial is None:
        st.info("Configure a roof and calculate financial inputs first. Your completed inputs will be reused here.")
        return
    st.write("Roof inputs:", roof)
    saved = st.session_state.get("ranking_inputs", {})
    with st.form("recommendation_inputs"):
        selected = st.multiselect("Panels to compare", service.catalogue.list_panel_ids(),
                                  default=saved.get("selected", service.catalogue.list_panel_ids()), key="ranking_panels")
        annual = st.number_input("Annual specific-yield assumption (kWh/kWp/year)", min_value=0.0, value=saved.get("annual"), key="ranking_annual_yield")
        weight = st.slider("Energy preference weight", 0.0, 1.0, saved.get("weight", 0.5), 0.05, key="ranking_weight")
        st.caption("Cost weight = 1 - energy weight. Enter actual module quotations and, when available, a string design for each panel. Empty quotes are blocked.")
        quotes = st.data_editor(pd.DataFrame(saved.get("quotes", {"panel_id": service.catalogue.list_panel_ids(),
            **{name: [float('nan')] * len(service.catalogue.list_panel_ids()) for name in
               ["price_per_module", "modules_per_string", "n_strings", "parallel_strings_per_mppt",
                "vmp_temp_coefficient_pct_per_c"]}})),
            disabled=["panel_id"], hide_index=True, use_container_width=True, key="panel_quotations")
        has_inverter = st.checkbox("Supply inverter specifications", value=saved.get("has_inverter", False), key="ranking_has_inverter")
        # Always render inside the form: editing a checkbox does not rerun a form.
        with st.expander("Inverter and string-design specifications"):
            model = st.text_input("Inverter model / specification source", value=saved.get("model", ""), key="ranking_inverter_model")
            specs = {}
            fields = [("rated_ac_power_kw", "Inverter AC rating (kW)"),
                      ("max_dc_input_power_kw", "Maximum DC input (kW)"),
                      ("max_dc_input_voltage_v", "Maximum DC voltage (V)"),
                      ("mppt_min_voltage_v", "MPPT minimum voltage (V)"),
                      ("mppt_max_voltage_v", "MPPT maximum voltage (V)"),
                      ("max_input_current_per_mppt_a", "MPPT operating current limit (A)"),
                      ("max_short_circuit_current_per_mppt_a", "MPPT short-circuit current limit (A)")]
            cols = st.columns(2)
            for i, (key, label) in enumerate(fields):
                with cols[i % 2]:
                    specs[key] = st.number_input(label, min_value=0.0, value=saved.get("specs", {}).get(key), key="ranking_" + key)
            specs["n_mppt_inputs"] = st.number_input("MPPT input count", min_value=1, value=saved.get("specs", {}).get("n_mppt_inputs", 1), key="ranking_mppt_count")
            minimum = st.number_input("Minimum design temperature (C)", value=saved.get("minimum", -5.0), key="ranking_minimum_temperature")
            maximum = st.number_input("Maximum design temperature (C)", value=saved.get("maximum", 45.0), key="ranking_maximum_temperature")
            cell_maximum = st.number_input("Maximum design cell temperature (C)", value=saved.get("cell_maximum"), key="ranking_maximum_cell_temperature")
        submitted = st.form_submit_button("Rank panel scenarios", type="primary")
    if submitted:
        st.session_state.pop("ranking_result", None)
        st.session_state.ranking_inputs = dict(selected=selected, annual=annual, weight=weight,
            quotes=quotes.to_dict("records"), has_inverter=has_inverter, model=model, specs=specs,
            minimum=minimum, maximum=maximum, cell_maximum=cell_maximum)
        try:
            if not selected:
                raise WorkflowError("Select at least one panel.")
            if minimum > maximum:
                raise WorkflowError("Minimum design temperature cannot exceed the maximum.")
            st.session_state.ranking_result = service.rank_panel_scenarios(
                roof, quotes[quotes.panel_id.isin(selected)].to_dict("records"),
                financial["parameters"], annual, weight,
                dict(specs, inverter_model=model) if has_inverter else None, (minimum, maximum, cell_maximum))
        except INPUT_ERRORS as exc:
            st.error(str(exc))
    result = st.session_state.get("ranking_result")
    if result is None:
        return
    rows = []
    for c in result["candidates"]:
        rows.append({"Panel": c["panel_id"], "Panels placed": c.get("panel_count"),
            "Capacity (kWp)": c.get("installed_dc_capacity_kwp"), "Annual scenario energy (kWh)": c.get("annual_energy_kwh"),
            "LCOE": c.get("financials", {}).get("lcoe_per_kwh"),
            "Gate verdict": c["feasibility"].get("overall_recommendation_eligibility", "BLOCKED_INPUT"),
            "Pareto rank": c["pareto"]["pareto_rank"], "Weighted rank": c["weighted"]["weighted_rank"],
            "Weighted score": c["weighted"]["weighted_score"],
            "Reason": c.get("input_error") or c["weighted"].get("exclusion_reason")})
    frame = pd.DataFrame(rows).sort_values(["Weighted rank", "Panel"], na_position="last")
    st.dataframe(frame, hide_index=True, use_container_width=True)
    order = result["weighted"]["ranked_order"]
    if order:
        winner = next(c for c in result["candidates"] if c["configuration_id"] == order[0])
        st.success(f"Top evaluated scenario: {winner['panel_id']} (your submitted assumptions and preference weights).")
        scored = frame[frame["Weighted rank"].notna()]
        fig = go.Figure(go.Scatter(x=scored.LCOE, y=scored["Annual scenario energy (kWh)"],
                                  text=scored.Panel, mode="markers+text"))
        fig.update_layout(xaxis_title="Scenario LCOE", yaxis_title="Annual scenario energy (kWh)", height=360)
        st.plotly_chart(fig, key="calculated_pareto", use_container_width=True)
    else:
        st.warning("No candidate passed all required gates. Supply missing quotations/electrical data or correct the reported failures.")
    st.download_button("Download evaluated ranking", frame.to_csv(index=False), "panel_ranking.csv", "text/csv")
    with st.expander("Candidate gates and ranking calculations"):
        st.json(result)


def live_mlops_workflow(service):
    st.subheader("Live model, registry and monitoring")
    st.button("Refresh live services")
    st.caption("Read at " + datetime.now(timezone.utc).isoformat())
    try:
        st.json(service.api("/api/v1/model/info"), expanded=False)
    except WorkflowError as exc:
        st.error(str(exc))
    serving = st.selectbox("Registry database", ["Serving registry", "Original tracking database"])
    try:
        snapshot = service.registry_snapshot(serving == "Serving registry")
        st.dataframe(snapshot["versions"], hide_index=True, use_container_width=True)
        st.dataframe(snapshot["aliases"], hide_index=True, use_container_width=True)
        runs = snapshot["runs"]
        st.dataframe(runs.drop(columns="artifact_uri"), hide_index=True, use_container_width=True)
        if not runs.empty:
            from src.mlops.artifacts import resolve_local_artifacts
            # Prefer a run with an existing chart; imported serving runs can have
            # only a model package, which is a valid registry state.
            available = {}
            for row in runs.itertuples():
                try:
                    available[row.run_uuid] = sorted((resolve_local_artifacts(row.artifact_uri) / "visualizations").glob("*.png"))
                except (OSError, ValueError):
                    available[row.run_uuid] = []
            choices = runs.run_uuid.tolist()
            default = next((i for i, rid in enumerate(choices) if available[rid]), 0)
            run_id = st.selectbox("Evaluation run", choices, index=default,
                format_func=lambda rid: str(runs.loc[runs.run_uuid == rid, "name"].iloc[0]))
            charts = available[run_id]
            if charts:
                chart = st.selectbox("Evaluation chart", charts, format_func=lambda p: p.name)
                st.image(str(chart), caption="Existing logged evaluation chart - not recomputed", use_container_width=True)
            else:
                st.info("No visualization artifacts are present for this run.")
    except (WorkflowError, OSError, ValueError) as exc:
        st.error(str(exc))
    try:
        monitor = service.monitoring_snapshot()
        st.dataframe(pd.DataFrame([{"Job": t["labels"].get("job"), "Target": t["scrapeUrl"],
            "Health": t["health"], "Last error": t["lastError"]} for t in monitor["targets"]]), hide_index=True)
        loaded = monitor["model_loaded"]
        st.metric("Live model-loaded gauge", loaded[0]["value"][1] if loaded else "No series")
    except WorkflowError as exc:
        st.error(str(exc))
    grafana = os.getenv("SOLARSELECT_GRAFANA_URL", "http://127.0.0.1:13000").rstrip("/")
    try:
        r = httpx.get(grafana + "/api/health", timeout=5)
        r.raise_for_status()
        st.write("Grafana database:", r.json()["database"], "| Version:", r.json()["version"])
    except (httpx.HTTPError, ValueError, KeyError):
        st.warning("Grafana is unavailable. Its dashboard has not been substituted with sample data.")
    st.link_button("Open Prometheus", os.getenv("SOLARSELECT_PROMETHEUS_BROWSER_URL", "http://127.0.0.1:19090"))
    st.link_button("Open Grafana dashboard", os.getenv("SOLARSELECT_GRAFANA_BROWSER_URL", grafana) + "/d/solarselect-mon/solarselect-monitoring")
