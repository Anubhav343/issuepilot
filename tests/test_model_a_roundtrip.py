"""Test that a saved and reloaded Model A predicts exactly like the original."""

import joblib
import numpy as np

from ml.baseline.model_a import build_model


def test_saved_model_predicts_like_original(tmp_path):
    texts = (
        ["app crashes with error on startup"] * 6
        + ["please add support for dark mode"] * 6
        + ["how do I change the font size"] * 6
    )
    labels = ["bug"] * 6 + ["feature"] * 6 + ["question"] * 6

    model = build_model(C=2.0, class_weight=None)
    model.fit(texts, labels)

    path = tmp_path / "model.joblib"
    joblib.dump({"pipeline": model}, path)
    reloaded = joblib.load(path)["pipeline"]

    new_texts = ["it crashes with an error", "add dark mode support", "how do I change fonts"]
    assert list(reloaded.predict(new_texts)) == list(model.predict(new_texts))
    assert np.allclose(reloaded.predict_proba(new_texts), model.predict_proba(new_texts))
    assert list(reloaded.predict(["it crashes with an error"])) == ["bug"]
