"""Golden archived evidence and negative tests; no model fitting or file edits."""
import copy
import json
from pathlib import Path

import numpy as np
import pytest

from src.energy_economics.types import ModelVariant
from src.model_lifecycle.csv_compat import archive_float, read_phase5_csv
from src.model_lifecycle.provenance import sha256_json
from src.model_lifecycle.training import trees_equal

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('version', ['1','2'])
def test_original_registered_smoke_input_hash_matches_without_rebinding(version):
    from src.model_lifecycle.dataset import contract_features
    frame = read_phase5_csv(ROOT/'data/processed/unisolar/peer_cohort/test.csv', nrows=8)[contract_features()]
    ref = json.loads((ROOT/f'model_registry/smoke/v{version}.json').read_text())
    assert sha256_json(frame.to_dict('records')) == ref['input_sha256']


def test_original_registered_input_example_values_are_exact():
    from src.model_lifecycle.dataset import contract_features
    path=ROOT/'model_registry/artifacts/models/m-39611cc16b604491a7096956b4751bb4/artifacts/input_example.json'
    example=json.loads(path.read_text())
    frame=read_phase5_csv(ROOT/'data/processed/unisolar/peer_cohort/test.csv',nrows=2)[contract_features()]
    assert example['columns'] == list(frame.columns)
    np.testing.assert_array_equal(frame.to_numpy(),np.array(example['data']))


@pytest.mark.parametrize('token', ['NaN','inf','-inf','','12bad','1e999'])
def test_archive_converter_rejects_invalid_tokens(token):
    with pytest.raises(ValueError):
        archive_float(token)


@pytest.mark.parametrize('field', ['threshold','value','impurity','missing_go_to_left'])
def test_inference_equality_never_ignores_prediction_fields(real_provider,field):
    original=real_provider.predictors[ModelVariant.PRIMARY_EXTRA_TREES].primary_model
    changed=copy.deepcopy(original)
    if field=='missing_go_to_left':
        nodes=changed.estimators_[0].tree_.__getstate__()['nodes']
        nodes[field][0] = 1-int(nodes[field][0])
    else:
        values=getattr(changed.estimators_[0].tree_,field)
        values.flat[0] += 1e-9
    assert not trees_equal(original,changed)  # strict check is still strict
    assert trees_equal(original,changed,include_impurity=False) is (field=='impurity')
