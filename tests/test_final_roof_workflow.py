"""Actual UI-to-engine checks for the final roof-button binding."""
import json
from datetime import datetime
import pytest
from streamlit.testing.v1 import AppTest
from app.backend.services import SolarSelectPlatformService

@pytest.mark.parametrize("selection,policy", [
    ("Automatic Optimization (Maximize Capacity)","both"),
    ("Forced Portrait","portrait"),
    ("Forced Landscape","landscape"),
])
def test_roof_button_matches_existing_engine(selection, policy):
    at=AppTest.from_file("app/frontend/main.py",default_timeout=30).run()
    at.sidebar.radio[0].set_value("Roof Configuration").run()
    at.radio[0].set_value(selection).run()
    panel=at.selectbox[0].value
    at.button[0].click().run()
    assert not at.exception and not at.error
    actual=json.loads(at.json[0].value)
    expected=SolarSelectPlatformService().roof_engine.run_dict(
        {"roof_id":"ROOF-COMMERCIAL-01","length":30.0,"width":20.0,
         "perimeter_setback":0.5,"walkway_gap":0.5,"allowed_orientations":policy},
        panel_id=panel,allowed_orientations=policy)
    # Executions have distinct UTC timestamps; all geometry/contract fields must match.
    datetime.fromisoformat(actual["engine_metadata"].pop("execution_timestamp"))
    datetime.fromisoformat(expected["engine_metadata"].pop("execution_timestamp"))
    assert actual==expected and actual["panel_count"]>0
    assert len(actual["placements"])==actual["panel_count"]


def test_invalid_ui_envelope_reports_validation_without_crash():
    at=AppTest.from_file("app/frontend/main.py",default_timeout=30).run()
    at.sidebar.radio[0].set_value("Roof Configuration").run()
    at.number_input[0].set_value(2.0)
    at.number_input[1].set_value(2.0)
    at.number_input[2].set_value(5.0).run()
    at.button[0].click().run()
    assert not at.exception and len(at.error)==1 and not at.json
