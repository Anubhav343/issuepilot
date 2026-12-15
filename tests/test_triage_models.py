"""Tests for the triage model wrappers using fake encoders and models: input shaping, output order and the MLflow setting."""

import numpy as np
import pandas as pd
import pytest

from ml.data.text import embedding_text
from ml.eval.metrics import LABELS
from services.common import config
from services.triage.models import EMBEDDING_MODEL_LABEL, Embedder, Labeler


class FakeEncoder:
    def __init__(self):
        self.calls = []

    def encode(self, texts, normalize_embeddings, convert_to_numpy):
        self.calls.append((texts, normalize_embeddings, convert_to_numpy))
        return np.array([[0.6, 0.8] for _ in texts], dtype=np.float32)


class FakeModel:
    def __init__(self):
        self.frames = []

    def predict(self, frame):
        self.frames.append(frame)
        return pd.DataFrame([[0.1, 0.7, 0.2]], columns=["bug", "feature", "question"])[LABELS]


def test_embedder_uses_the_training_text_and_asks_for_unit_vectors():
    encoder = FakeEncoder()
    vector = Embedder(encoder).embed("Crash on save", "Steps to Reproduce: it closes")
    texts, normalize, as_numpy = encoder.calls[0]
    assert texts == [embedding_text("Crash on save", "Steps to Reproduce: it closes", strip_template=True)]
    assert normalize is True and as_numpy is True
    assert vector == pytest.approx([0.6, 0.8])
    assert all(type(x) is float for x in vector)


def test_embedder_accepts_a_null_title_or_body():
    encoder = FakeEncoder()
    Embedder(encoder).embed(None, None)
    assert encoder.calls[0][0] == [embedding_text("", "", strip_template=True)]


def test_embedder_label_matches_the_stored_vectors():
    assert Embedder.label == EMBEDDING_MODEL_LABEL == "BAAI/bge-small-en-v1.5+template-stripped"


def test_labeler_returns_probabilities_in_label_order():
    model = FakeModel()
    probs = Labeler(model, 1).predict("Crash", "It closes")
    assert list(probs) == LABELS
    assert probs == pytest.approx({"bug": 0.1, "feature": 0.7, "question": 0.2})
    assert model.frames[0].to_dict("list") == {"title": ["Crash"], "body": ["It closes"]}


def test_labeler_accepts_a_null_body_and_reports_name_and_version():
    model = FakeModel()
    labeler = Labeler(model, 1)
    labeler.predict("Crash", None)
    assert model.frames[0]["body"].tolist() == [""]
    assert (labeler.name, labeler.version) == ("issuepilot-labeler", "1")


def test_mlflow_tracking_uri_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    assert config.mlflow_tracking_uri() == "sqlite:///mlflow.db"
    monkeypatch.delenv("MLFLOW_TRACKING_URI")
    with pytest.raises(RuntimeError, match="MLFLOW_TRACKING_URI"):
        config.mlflow_tracking_uri()
