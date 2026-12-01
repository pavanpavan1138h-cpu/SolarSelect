"""Real application workflow regressions; no fitting or approved artifact writes."""
from copy import deepcopy

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from app.backend.services import SolarSelectPlatformService
from app.backend.workflows import WorkflowError


@pytest.fixture
def service():
    return SolarSelectPlatformService()


@pytest.fixture
def financial_inputs():
    return dict(annual_energy=45000., panel_cost=25000., inverter_cost=5000., other_capex=5000.,
        subsidy=5000., annual_opex=0., discount_rate=.05, purchase_tariff=.2, export_tariff=.1,
        degradation_rate=.0055, self_consumption_ratio=11/15, years=25,
        currency="AUD", rate_basis="real", quote_source="Controlled arithmetic validation fixture")


def test_financial_workflow_independent_annuity(service, financial_inputs):
    result = service.calculate_financials(financial_inputs)["financials"]
    factor = (1 - (.9945 / 1.05) ** 25) / (.05 + .0055)
    assert result["npv"] == pytest.approx(-30000 + 7800 * factor, abs=1e-8)
    assert result["lcoe_per_kwh"] == pytest.approx(30000 / (45000 * factor), abs=1e-12)
    assert result["simple_payback_years"] == pytest.approx(3.877014898795256)
    assert result["discounted_payback_years"] == pytest.approx(4.428177438454563)
    assert result["evidence_status"] == "SCENARIO_BASED_UNVALIDATED"


@pytest.mark.parametrize("key,value", [("annual_energy", 0), ("panel_cost", None),
    ("discount_rate", float("nan")), ("years", 2.5), ("years", 41),
    ("degradation_rate", 1), ("purchase_tariff", -1), ("quote_source", ""), ("currency", "")])
def test_financial_workflow_rejects_bad_inputs(service, financial_inputs, key, value):
    financial_inputs[key] = value
    with pytest.raises(ValueError):
        service.calculate_financials(financial_inputs)


def test_history_uses_unchanged_heldout_features(service, real_client, historical_rows):
    original = service.historical_data()
    sample = original.iloc[0]
    seen = []
    def api(path, body=None):
        if body:
            seen.extend(body["rows"])
        response = real_client.get(path) if body is None else real_client.post(path, json=body)
        assert response.status_code == 200
        return response.json()
    service.api = api
    result = service.predict_history(sample.SiteKey, sample.Date, sample.Date)
    assert seen[0]["features"] == historical_rows[0]
    assert result["rows"].iloc[0]["Observed yield (kWh/kWp/day)"] == sample.target_daily_yield
    assert np.isfinite(result["rows"]["Predicted energy (kWh/day)"]).all()
    with pytest.raises(WorkflowError, match="No held-out"):
        service.predict_history(-1, sample.Date, sample.Date)
    with pytest.raises(WorkflowError, match="Start date"):
        service.predict_history(sample.SiteKey, "2022-04-01", "2022-03-01")


@pytest.fixture
def quoted_candidates():
    return [dict(panel_id="PNL-CANADIAN-445W", price_per_module=200., modules_per_string=17.,
                 n_strings=5., parallel_strings_per_mppt=1., vmp_temp_coefficient_pct_per_c=-.3),
            dict(panel_id="PNL-TRINA-330W", price_per_module=100., modules_per_string=15.,
                 n_strings=6., parallel_strings_per_mppt=1., vmp_temp_coefficient_pct_per_c=-.3)]


@pytest.fixture
def inverter():
    return dict(inverter_model="Controlled electrical validation fixture", rated_ac_power_kw=30.,
        max_dc_input_power_kw=50., max_dc_input_voltage_v=1200., mppt_min_voltage_v=200.,
        mppt_max_voltage_v=1000., max_input_current_per_mppt_a=30.,
        max_short_circuit_current_per_mppt_a=40., n_mppt_inputs=10)


@pytest.fixture
def roof():
    return dict(roof_id="REAL-ENGINE-VALIDATION", length=20., width=15., perimeter_setback=.5,
                walkway_gap=.5, allowed_orientations="both")


def test_ranking_reacts_to_quotes_and_weights(service, financial_inputs, quoted_candidates, inverter, roof):
    energy = service.rank_panel_scenarios(roof, quoted_candidates, financial_inputs, 1400., 1., inverter, (-5.,45.,70.))
    cost = service.rank_panel_scenarios(roof, quoted_candidates, financial_inputs, 1400., 0., inverter, (-5.,45.,70.))
    by_id = {c["configuration_id"]: c for c in energy["candidates"]}
    assert len(energy["weighted"]["ranked_order"]) == 2
    assert by_id[energy["weighted"]["ranked_order"][0]]["panel_id"] == "PNL-CANADIAN-445W"
    assert by_id[cost["weighted"]["ranked_order"][0]]["panel_id"] == "PNL-TRINA-330W"
    assert len(energy["pareto"]["pareto_set"]) == 2
    for candidate in energy["candidates"]:
        assert candidate["feasibility"]["overall_recommendation_eligibility"] == "RECOMMENDATION_ELIGIBLE"
        assert candidate["energy_basis"] == "USER_SCENARIO_UNVALIDATED"
    quoted_candidates[1]["price_per_module"] = 10000.
    changed = service.rank_panel_scenarios(roof, quoted_candidates, financial_inputs, 1400., 0., inverter, (-5.,45.,70.))
    assert by_id[changed["weighted"]["ranked_order"][0]]["panel_id"] == "PNL-CANADIAN-445W"


def test_ranking_does_not_pass_missing_or_failed_gates(service, financial_inputs, quoted_candidates, inverter, roof):
    blocked = service.rank_panel_scenarios(roof, quoted_candidates, financial_inputs, 1400., .5)
    assert blocked["weighted"]["ranked_order"] == []
    assert all(c["feasibility"]["electrical"] == "NOT_EVALUATED_INSUFFICIENT_SPECIFICATIONS" for c in blocked["candidates"])
    quoted_candidates[0]["n_strings"] = 4
    quoted_candidates[1]["price_per_module"] = None
    failed = service.rank_panel_scenarios(roof, quoted_candidates, financial_inputs, 1400., .5, inverter, (-5.,45.,70.))
    assert failed["weighted"]["ranked_order"] == []
    assert "input_error" in failed["candidates"][1]
    assert failed["candidates"][0]["feasibility"]["electrical"] == "INCOMPATIBLE"


def test_roof_state_survives_page_navigation():
    at = AppTest.from_file("app/frontend/main.py", default_timeout=30).run()
    at.sidebar.radio[0].set_value("Roof Configuration").run()
    at.number_input[0].set_value(20.).run()
    at.button[0].click().run()
    assert not at.exception
    at.sidebar.radio[0].set_value("Overview").run()
    at.sidebar.radio[0].set_value("Roof Configuration").run()
    assert at.number_input[0].value == 20.
    assert at.json
    at.number_input[0].set_value(21.).run()
    assert not at.json  # Results cannot silently outlive their geometry inputs.


def test_financial_inputs_and_calculation_survive_navigation():
    at = AppTest.from_file("app/frontend/main.py", default_timeout=30).run()
    at.sidebar.radio[0].set_value("Financial Analysis").run()
    values = {"Annual energy reference (kWh)": 45000., "Panel cost total": 25000.,
        "Inverter cost total": 5000., "Other installation CAPEX": 5000.,
        "Upfront subsidy": 5000., "Annual operating cost": 0., "Purchase tariff per kWh": .2,
        "Export tariff per kWh": .1, "Self consumption (%)": 100 * 11/15,
        "Discount rate (%)": 5., "Annual degradation (%)": .55}
    for widget in at.number_input:
        if widget.label in values:
            widget.set_value(values[widget.label])
    at.text_input[0].set_value("Controlled arithmetic validation fixture")
    next(s for s in at.selectbox if s.label == "Rate basis").set_value("real")
    at.button[0].click().run()
    assert not at.exception
    assert any("74,383.84" in m.value for m in at.metric)
    at.sidebar.radio[0].set_value("Overview").run()
    at.sidebar.radio[0].set_value("Financial Analysis").run()
    assert not at.exception
    assert next(w for w in at.number_input if w.label == "Annual energy reference (kWh)").value == 45000.
    assert at.text_input[0].value == "Controlled arithmetic validation fixture"
    at.button[0].click().run()
    assert any("74,383.84" in m.value for m in at.metric)
    next(w for w in at.number_input if w.label == "Upfront subsidy").set_value(40000.)
    at.button[0].click().run()
    assert not at.exception
    assert not at.metric
    at.sidebar.radio[0].set_value("Overview").run()
    at.sidebar.radio[0].set_value("Financial Analysis").run()
    assert next(w for w in at.number_input if w.label == "Annual energy reference (kWh)").value == 45000.
    next(w for w in at.number_input if w.label == "Upfront subsidy").set_value(5000.)
    at.button[0].click().run()
    assert not at.exception
    assert any("74,383.84" in m.value for m in at.metric)
    next(w for w in at.number_input if w.label == "Upfront subsidy").set_value(40000.)
    at.button[0].click().run()
    next(w for w in at.number_input if w.label == "Upfront subsidy").set_value(5000.)
    at.button[0].click().run()
    assert not at.exception
    assert any("74,383.84" in m.value for m in at.metric)


def test_ranking_can_correct_an_invalid_temperature_immediately(service, financial_inputs, roof, quoted_candidates, inverter):
    at = AppTest.from_file("app/frontend/main.py", default_timeout=30).run()
    at.session_state.roof_spec = roof
    at.session_state.financial_result = service.calculate_financials(financial_inputs)
    at.session_state.ranking_inputs = dict(quotes=quoted_candidates, annual=1400.,
        has_inverter=True, model=inverter["inverter_model"], specs={k:v for k,v in inverter.items() if k != "inverter_model"},
        minimum=-5., maximum=45., cell_maximum=70.)
    at.sidebar.radio[0].set_value("Recommendations").run()
    at.button[0].click().run()
    assert any("Top evaluated scenario" in x.value for x in at.success)
    next(w for w in at.number_input if w.label == "Minimum design temperature (C)").set_value(80.)
    at.button[0].click().run()
    assert at.error and not at.success
    next(w for w in at.number_input if w.label == "Minimum design temperature (C)").set_value(-5.)
    at.button[0].click().run()
    assert not at.exception
    assert any("Top evaluated scenario" in x.value for x in at.success)
