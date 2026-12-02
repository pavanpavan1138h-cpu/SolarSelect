"""Compact read-only Responsible AI view; no promotion or deployment buttons."""
from pathlib import Path
import streamlit as st
from governance.view import DELIVERABLES, summary


def render_governance():
    st.subheader('Governance and Responsible AI')
    root = Path(__file__).resolve().parents[3]
    try:
        data = summary(root)
    except Exception:
        st.warning('Governance evidence is unavailable. No approval or compliance status can be inferred.')
        return
    reg = data['lifecycle_registry']
    c1, c2, c3 = st.columns(3)
    c1.metric('Lifecycle production version', reg.get('production_version', 'Unavailable'))
    c2.metric('Private audit integrity', 'Verified' if data['audit']['intact'] else 'FAILED')
    c3.metric('Release approval', 'Review required' if not data['approval']['configured'] else 'Version approval required')
    st.caption('Lifecycle registry state is separate from the API selected source. No model is promoted by this page.')
    st.warning('Release approvers and provisional threshold sign-off remain TBD. GOSL is undefined. No regulatory certification is claimed.')
    for card in data['model_cards'].get('models', []):
        with st.expander(card['name']):
            st.json(card)
    if reg.get('versions'):
        st.dataframe(reg['versions'], hide_index=True, use_container_width=True)
    with st.expander('Recent lifecycle decisions without private actor details'):
        st.json(reg.get('recent_decisions', []))
    name = st.selectbox('Governance document', DELIVERABLES, key='governance_document')
    path = root / 'docs/governance/person4' / f'{name}.md'
    if path.exists():
        with st.expander('Read selected governance document'):
            st.markdown(path.read_text(encoding='utf-8'), unsafe_allow_html=False)
        st.download_button('Download selected policy', path.read_text(encoding='utf-8'), file_name=path.name, mime='text/markdown')
    st.caption('Drift alerts are investigation signals, not authorization to retrain or promote. Engineering and financial outputs require qualified human review.')
