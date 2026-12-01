"""Regression contracts for reproduced browser defects, with chart-derived oracles."""
import json
import pytest
from streamlit.testing.v1 import AppTest


def page(name, demo=False):
    at=AppTest.from_file('app/frontend/main.py',default_timeout=30).run()
    at.sidebar.radio[0].set_value(name).run()
    if demo: at.checkbox[0].check().run()
    assert not at.exception
    return at


def markup(at):
    return '\n'.join(m.value for m in at.markdown)


def chart(at):
    return json.loads(at.get('plotly_chart')[0].proto.spec)


def test_roof_metrics_are_html_cards_without_markdown_code_blocks():
    at=page('Roof Configuration')
    assert not at.code
    assert '600.0 m²' in markup(at)
    assert '<div class="ss-metric-value">600.0 m²</div>' in markup(at)


def test_energy_total_matches_rendered_25_year_series():
    at=page('Energy Analysis',True); spec=chart(at)
    series={x['name']:x['y'] for x in spec['data']}
    assert len(spec['data'][1]['x'])==25
    assert f"{sum(series['Constant Baseline'])/1000:,.1f} MWh" in markup(at)
    assert f"{sum(series['Compounded Degradation (0.55%/yr)'])/1000:,.1f} MWh" in markup(at)
    assert 'kWh/kWp/day' in markup(at)


def test_financial_headlines_match_chart_and_recovery_interpolation():
    at=page('Financial Analysis',True); values=chart(at)['data'][0]['y'];text=markup(at)
    assert values[0]==-30000
    assert f'{values[-1]:+,.0f} AUD' in text
    cross=next(i for i,x in enumerate(values) if x>=0)
    discounted=cross-1-values[cross-1]/(values[cross]-values[cross-1])
    assert f'Discounted: {discounted:.1f} Years' in text
    # Independent PV annuity with growth (g=-0.0055), not page helper.
    pv_factor=(1-(0.9945/1.05)**25)/(0.05+0.0055)
    assert f'${30000/(45000*pv_factor):.3f} /kWh' in text
    assert 'no OPEX' in text and '3.9 Years' in text


def test_default_recommendation_checklist_does_not_claim_candidate_passes():
    at=page('Recommendations')
    table=at.dataframe[0].value
    assert table.iloc[:3]['Verdict'].tolist()==['NOT_EVALUATED']*3
    assert not (table['Status']=='PASS').any()


def test_recommendation_preview_does_not_claim_uncomputed_mcda_consensus():
    at=page('Recommendations',True); text=markup(at)
    assert 'MCDA Not Evaluated' in text and '0.942' not in text and 'CONSENSUS' not in text
    spec=chart(at); front=spec['data'][0]
    # Neither frontier point dominates the other: both energy and cost rise.
    points=sorted(zip(front['x'],front['y']))
    assert len(points)==2 and points[0][0]<points[1][0] and points[0][1]<points[1][1]


def test_mlops_reference_qualifies_provenance_and_live_connection():
    text=markup(page('Model & MLOps Centre'))
    assert 'Zero Leakage' not in text
    assert 'imputation requires separate leakage review' in text
    assert 'static reference view' in text and 'available separately' in text
