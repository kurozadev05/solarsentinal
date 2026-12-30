"""Check that the pinned scientific packages work together. Uses synthetic data."""

import numpy as np
import shap
from astropy import units as u
from sklearn.metrics import roc_auc_score
from sunpy.time import parse_time
from xgboost import XGBClassifier


def test_xgboost_and_shap_are_compatible():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(300, 3))
    y = (x[:, 0] > 0).astype(int)
    model = XGBClassifier(n_estimators=20, max_depth=2).fit(x, y)
    assert roc_auc_score(y, model.predict_proba(x)[:, 1]) > 0.95

    # SHAP is additive: base value + contributions = raw model margin
    explanation = shap.TreeExplainer(model)(x)
    margin = explanation.base_values + explanation.values.sum(axis=1)
    np.testing.assert_allclose(margin, model.predict(x, output_margin=True), atol=1e-3)
    assert np.abs(explanation.values).mean(axis=0).argmax() == 0


def test_astropy_and_sunpy():
    assert (1 * u.AA).to(u.nm).value == 0.1
    assert parse_time("2024-05-14T16:51:00").isot.startswith("2024-05-14T16:51")
