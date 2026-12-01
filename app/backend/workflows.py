"""Dashboard workflows using the approved HTTP contract and existing Phase 8 engines."""
import math
import os
import sqlite3
from pathlib import Path

import pandas as pd

from src.energy_economics.degradation import Phase8DegradationEngine
from src.energy_economics.financial import Phase8FinancialEngine
from src.energy_economics.system_cost import Phase8SystemCostEngine
from src.energy_economics.feasibility import FeasibilityEvaluator
from src.energy_economics.electrical import Phase8ElectricalEngine
from src.energy_economics.pareto import Phase8ParetoEngine
from src.energy_economics.weighted_ranking import Phase8WeightedRankingEngine
from src.energy_economics.types import CostItem, InverterSpecs, StringDesign, ModuleElectricalSpecs
from src.energy_economics.exceptions import Phase8Error
from src.roof_fit.exceptions import RoofFitError

ROOT = Path(__file__).resolve().parents[2]


class WorkflowError(ValueError):
    """An actionable input or service error safe to display in the dashboard."""


def number(value, name, minimum=0, positive=False):
    if value is None or isinstance(value, bool):
        raise WorkflowError(f"Supply {name}.")
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise WorkflowError(f"{name} must be a finite number.") from None
    if not math.isfinite(value) or value < minimum or (positive and value <= 0):
        raise WorkflowError(f"{name} must be finite and {'positive' if positive else f'at least {minimum}'}.")
    return value


class DashboardWorkflows:
    def api(self, path, body=None):
        import httpx
        url = os.getenv("SOLARSELECT_API_URL", "http://127.0.0.1:8000").rstrip("/")
        try:
            with httpx.Client(base_url=url, timeout=30) as client:
                response = client.get(path) if body is None else client.post(path, json=body)
            result = response.json()
        except (httpx.HTTPError, ValueError):
            raise WorkflowError("FastAPI is unavailable. Check its URL and readiness; no substitute model was used.") from None
        if response.is_error:
            error = result.get("error", {})
            raise WorkflowError(f"{error.get('code', response.status_code)}: {error.get('message', 'Request failed')}")
        return result

    def historical_data(self):
        # These are already prepared, authentic held-out records; never engineer new lags here.
        return pd.read_csv(ROOT / "data/processed/unisolar/peer_cohort/test.csv")

    def predict_history(self, site, start, end, variant="primary_extra_trees"):
        data = self.historical_data()
        dates = pd.to_datetime(data.Date).dt.date
        start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        if start > end:
            raise WorkflowError("Start date must not follow end date.")
        selected = data[(data.SiteKey == site) & (dates >= start) & (dates <= end)].sort_values("Date")
        if selected.empty:
            raise WorkflowError("No held-out observations exist for this site/date range.")
        names = self.api("/api/v1/model/schema")["ordered_feature_names"]
        results = []
        for offset in range(0, len(selected), 100):
            rows = selected.iloc[offset:offset + 100][names].to_dict("records")
            response = self.api("/api/v1/predict/batch", {"rows": [
                {"scenario": "historical_site_day", "features": row, "model_variant": variant}
                for row in rows
            ]})
            results.extend(response["results"])
        selected = selected.copy()
        selected["Predicted yield (kWh/kWp/day)"] = [r["predicted_specific_yield_kwh_per_kwp_day"] for r in results]
        selected["Observed yield (kWh/kWp/day)"] = selected.target_daily_yield
        selected["Predicted energy (kWh/day)"] = selected["Predicted yield (kWh/kWp/day)"] * selected.kWp
        selected["Observed energy (kWh/day)"] = selected.target_daily_yield * selected.kWp
        return {"rows": selected[["SiteKey", "Date", "kWp", "Predicted yield (kWh/kWp/day)",
                                  "Observed yield (kWh/kWp/day)", "Predicted energy (kWh/day)",
                                  "Observed energy (kWh/day)"]],
                "model": results[0]["model"], "request_ids": [r["request_id"] for r in results],
                "energy_basis": results[0]["energy_basis"]}

    def calculate_financials(self, inputs):
        p = dict(inputs)
        for key in ("annual_energy", "panel_cost", "inverter_cost", "other_capex", "subsidy",
                    "annual_opex", "discount_rate", "purchase_tariff", "export_tariff", "degradation_rate"):
            p[key] = number(p.get(key), key, positive=key == "annual_energy")
        p["self_consumption_ratio"] = number(p.get("self_consumption_ratio"), "self consumption")
        if p["self_consumption_ratio"] > 1 or p["degradation_rate"] >= 1:
            raise WorkflowError("Self consumption must be at most 100%; degradation must be below 100%.")
        years = number(p.get("years"), "project lifetime", positive=True)
        if not years.is_integer() or years > 40:
            raise WorkflowError("Project lifetime must be an integer from 1 to 40.")
        p["years"] = int(years)
        currency = str(p.get("currency", "")).strip().upper()
        if len(currency) != 3 or not currency.isalpha():
            raise WorkflowError("Enter a three-letter currency code.")
        if not str(p.get("quote_source", "")).strip():
            raise WorkflowError("Supply a quotation or assumption source.")
        items = [CostItem(name, category, subcategory, p[key], currency, source=p["quote_source"])
                 for name, category, subcategory, key in [
                     ("Panels", "CAPEX", "panels", "panel_cost"),
                     ("Inverter", "CAPEX", "inverter", "inverter_cost"),
                     ("Installation and BOS", "CAPEX", "bos", "other_capex"),
                     ("Upfront subsidy", "CAPEX", "subsidies", "subsidy"),
                     ("Maintenance", "OPEX", "maintenance", "annual_opex")]]
        costs = Phase8SystemCostEngine().evaluate_system_cost(items, rate_basis=p["rate_basis"])
        profile = Phase8DegradationEngine().evaluate_degradation(
            p["annual_energy"], "compounded", p["degradation_rate"], p["years"],
            evidence_status="SCENARIO_BASED_UNVALIDATED")
        result = Phase8FinancialEngine().evaluate_financials(
            costs, profile, p["years"], p["discount_rate"], p["rate_basis"], "net",
            self_consumption_ratio=p["self_consumption_ratio"],
            purchase_tariff=p["purchase_tariff"], export_tariff=p["export_tariff"])
        return {"parameters": p, "financials": result.to_dict(), "profile": profile.to_dict(), "result": result}

    def rank_panel_scenarios(self, roof, quotes, financial_inputs, annual_specific_yield,
                             energy_weight, inverter=None, temperatures=(-5., 45., None)):
        yield_value = number(annual_specific_yield, "annual specific-yield assumption", positive=True)
        weight = number(energy_weight, "energy weight")
        if weight > 1:
            raise WorkflowError("Energy weight must be between 0 and 1.")
        inv = InverterSpecs(**inverter) if inverter else None
        if inv:
            for key, value in inverter.items():
                if key != "inverter_model":
                    number(value, key, positive=True)
            if not inv.inverter_model.strip() or int(inv.n_mppt_inputs) != inv.n_mppt_inputs:
                raise WorkflowError("Provide an inverter model and an integral MPPT input count.")
            if inv.mppt_min_voltage_v >= inv.mppt_max_voltage_v:
                raise WorkflowError("MPPT minimum voltage must be below its maximum.")
            if len(temperatures) != 3 or temperatures[2] is None:
                raise WorkflowError("Supply the maximum design cell temperature; ambient temperature is not a substitute.")
            for value in temperatures:
                number(value, "design temperature", minimum=-100)
        candidates = []
        for quote in quotes:
            panel_id = quote["panel_id"]
            try:
                price = number(quote.get("price_per_module"), f"module price for {panel_id}", positive=True)
                layout = self.roof_engine.run_dict(roof, panel_id=panel_id,
                                                 allowed_orientations=roof.get("allowed_orientations", "both"))
                p = dict(financial_inputs, panel_cost=price * layout["panel_count"],
                         annual_energy=yield_value * layout["installed_dc_capacity_kwp"])
                financial = self.calculate_financials(p)
                electrical = None
                if inv:
                    ns = number(quote.get("modules_per_string"), "modules per string", positive=True)
                    strings = number(quote.get("n_strings"), "string count", positive=True)
                    parallel = number(quote.get("parallel_strings_per_mppt"), "parallel strings per MPPT", positive=True)
                    if not all(v.is_integer() for v in (ns, strings, parallel)):
                        raise WorkflowError("String counts must be integral.")
                    if strings > parallel * inv.n_mppt_inputs:
                        raise WorkflowError("String count exceeds the supplied MPPT input allocation.")
                    design = StringDesign(int(ns), int(strings), int(parallel), *temperatures)
                    panel = self.catalogue.get_panel(panel_id)
                    coefficient = number(quote.get("vmp_temp_coefficient_pct_per_c"),
                                         "quoted Vmp temperature coefficient", minimum=-10)
                    module = ModuleElectricalSpecs(**{key: getattr(panel, key) for key in
                        ("voc_v", "isc_a", "vmp_v", "imp_a", "max_system_voltage_v",
                         "max_series_fuse_rating_a", "voc_temp_coefficient_pct_per_c", "isc_temp_coefficient_pct_per_c")},
                        vmp_temp_coefficient_pct_per_c=coefficient, rated_power_wp=panel.rated_power_wp)
                    electrical = Phase8ElectricalEngine().evaluate_compatibility(
                        module, inv, design, total_panel_count=layout["panel_count"])
                gates = FeasibilityEvaluator(self.catalogue).evaluate(
                    layout, electrical, financial["result"], "PREDICTION_AVAILABLE")
                fin = financial["financials"]
                candidates.append({"configuration_id": layout["configuration_id"], "panel_id": panel_id,
                    "panel_count": layout["panel_count"], "installed_dc_capacity_kwp": layout["installed_dc_capacity_kwp"],
                    "annual_energy_kwh": p["annual_energy"], "financials": fin,
                    "feasibility": gates.to_dict(), "energy_basis": "USER_SCENARIO_UNVALIDATED"})
            except (ValueError, TypeError, ArithmeticError, Phase8Error, RoofFitError) as exc:
                candidates.append({"configuration_id": panel_id, "panel_id": panel_id,
                                   "input_error": str(exc), "feasibility": {}})
        pareto = Phase8ParetoEngine().evaluate_pareto_ranking(candidates)
        weighted = Phase8WeightedRankingEngine().evaluate_weighted_ranking(
            candidates, {"annual_energy": weight, "lcoe": 1 - weight})
        for c in candidates:
            cid = c["configuration_id"]
            c["pareto"] = pareto.candidates[cid].to_dict()
            c["weighted"] = weighted.candidates[cid].to_dict()
        return {"candidates": candidates, "pareto": pareto.to_dict(), "weighted": weighted.to_dict()}

    def registry_snapshot(self, serving=True):
        relative = ".person2-local/registry/mlflow.db" if serving else "mlflow.db"
        path = ROOT / relative
        if not path.is_file():
            raise WorkflowError("The selected local MLflow database is unavailable.")
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as connection:
            versions = pd.read_sql_query("SELECT name, version, run_id, status FROM model_versions", connection)
            aliases = pd.read_sql_query("SELECT name, alias, version FROM registered_model_aliases", connection)
            runs = pd.read_sql_query("SELECT run_uuid, name, status, artifact_uri FROM runs ORDER BY start_time DESC", connection)
        return {"versions": versions, "aliases": aliases, "runs": runs}

    def monitoring_snapshot(self):
        import httpx
        base = os.getenv("SOLARSELECT_PROMETHEUS_URL", "http://127.0.0.1:19090").rstrip("/")
        try:
            with httpx.Client(timeout=8) as client:
                targets = client.get(base + "/api/v1/targets")
                targets.raise_for_status()
                metrics = client.get(base + "/api/v1/query", params={"query": "solarselect_model_loaded"})
                metrics.raise_for_status()
            return {"targets": targets.json()["data"]["activeTargets"], "model_loaded": metrics.json()["data"]["result"]}
        except (httpx.HTTPError, KeyError, ValueError):
            raise WorkflowError("Prometheus is unavailable or returned an invalid response.") from None
