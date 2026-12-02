"""Deterministic candidate training with the frozen Phase 5 algorithm and hyperparameters."""
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor


def train_candidate(train_frame, feature_names, target, hyperparameters, seed):
    """Fit an ExtraTreesRegressor on a DataFrame so feature_names_in_ matches the serving contract."""
    model = ExtraTreesRegressor(random_state=seed, **hyperparameters)
    model.fit(train_frame[feature_names], train_frame[target])
    if list(model.feature_names_in_) != list(feature_names):
        raise ValueError("fitted estimator feature order differs from the serving contract")
    return model


def prediction_fingerprint(predictions, decimals=9):
    """Stable digest of predictions for reproducibility records."""
    import hashlib
    return hashlib.sha256(np.round(np.asarray(predictions, float), decimals).tobytes()).hexdigest()


def trees_equal(a, b, *, include_impurity=True):
    """Exact forest equality; optionally exclude non-serving training impurity.

    The strict default is unchanged. Cross-compiler impurity accumulations can
    differ while every inference field and leaf value remains exactly equal.
    No prediction field receives a tolerance or is omitted by this option.
    """
    if a.get_params(deep=False) != b.get_params(deep=False) or len(a.estimators_) != len(b.estimators_):
        return False
    for x, y in zip(a.estimators_, b.estimators_):
        sx, sy = x.tree_.__getstate__(), y.tree_.__getstate__()
        if sx.keys() != sy.keys():
            return False
        for k in sx:
            if k == 'nodes' and not include_impurity:
                if sx[k].dtype != sy[k].dtype or sx[k].shape != sy[k].shape:
                    return False
                same = all(np.array_equal(sx[k][field], sy[k][field]) for field in sx[k].dtype.names if field != 'impurity')
            else:
                same = np.array_equal(sx[k], sy[k]) if isinstance(sx[k], np.ndarray) else sx[k] == sy[k]
            if not same:
                return False
    return True
