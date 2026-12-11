"""Tests for the serving wrapper, using a tiny Model A."""

from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd
import pytest

from ml.baseline.model_a import build_model
from ml.eval.metrics import LABELS
from ml.serving.labeler import LabelerModel


@pytest.fixture
def wrapper_a(tmp_path):
    texts = (["app crashes with error on startup"] * 6
             + ["please add support for dark mode"] * 6
             + ["how do I change the font size"] * 6)
    labels = ["bug"] * 6 + ["feature"] * 6 + ["question"] * 6
    model = build_model(C=2.0, class_weight=None)
    model.fit(texts, labels)

    path = tmp_path / "model_a.joblib"
    joblib.dump({"pipeline": model, "strip_template": False}, path)

    context = SimpleNamespace(artifacts={"model": str(path)})
    wrapper = LabelerModel("A")
    wrapper.load_context(context)
    return wrapper, context


def test_returns_one_probability_per_label(wrapper_a):
    wrapper, ctx = wrapper_a
    df = pd.DataFrame({"title": ["it crashes with an error", "add dark mode support"],
                       "body": ["", ""]})
    out = wrapper.predict(ctx, df)
    assert list(out.columns) == LABELS
    assert out.shape == (2, 3)
    assert np.allclose(out.sum(axis=1), 1.0)


def test_predicts_the_expected_label(wrapper_a):
    wrapper, ctx = wrapper_a
    df = pd.DataFrame({"title": ["it crashes with an error", "add dark mode support"],
                       "body": ["", ""]})
    out = wrapper.predict(ctx, df)
    assert out.iloc[0].idxmax() == "bug"
    assert out.iloc[1].idxmax() == "feature"


def test_missing_text_is_treated_as_empty(wrapper_a):
    wrapper, ctx = wrapper_a
    with_missing = pd.DataFrame({"title": [None, "it crashes with an error"],
                                 "body": [np.nan, None]})
    with_empty = pd.DataFrame({"title": ["", "it crashes with an error"], "body": ["", ""]})
    assert np.allclose(wrapper.predict(ctx, with_missing), wrapper.predict(ctx, with_empty))


def test_empty_input_gives_empty_output(wrapper_a):
    wrapper, ctx = wrapper_a
    out = wrapper.predict(ctx, pd.DataFrame({"title": [], "body": []}))
    assert out.shape == (0, 3)
    assert list(out.columns) == LABELS


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError):
        LabelerModel("C")
