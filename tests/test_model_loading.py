"""Tests for loading the triage models from baked folders with fakes: the recorded version, the folder arguments and the optional settings."""

import json
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

from ml.eval.metrics import LABELS
from services.common import config
from services.triage.models import EMBEDDING_MODEL_ID, Embedder, Labeler


class FakeModel:
    def predict(self, frame):
        return pd.DataFrame([[0.2, 0.3, 0.5]], columns=LABELS)


def test_labeler_from_directory_reports_the_recorded_version(tmp_path, monkeypatch):
    (tmp_path / "registry.json").write_text(json.dumps({"name": "issuepilot-labeler", "alias": "champion", "version": "3"}))
    loaded = []
    monkeypatch.setattr("mlflow.pyfunc.load_model", lambda path: loaded.append(path) or FakeModel())
    labeler = Labeler.from_directory(tmp_path)
    assert loaded == [str(tmp_path)]
    assert (labeler.name, labeler.version) == ("issuepilot-labeler", "3")
    assert labeler.predict("Crash", "It closes") == pytest.approx({"bug": 0.2, "feature": 0.3, "question": 0.5})


def test_labeler_from_directory_needs_the_registry_record(tmp_path, monkeypatch):
    monkeypatch.setattr("mlflow.pyfunc.load_model", lambda path: FakeModel())
    with pytest.raises(FileNotFoundError):
        Labeler.from_directory(tmp_path)


@pytest.mark.parametrize("model_dir, expected", [("/opt/embedder", "/opt/embedder"), (None, EMBEDDING_MODEL_ID)])
def test_embedder_loads_the_folder_when_given_and_the_model_id_otherwise(monkeypatch, model_dir, expected):
    asked = []
    fake = SimpleNamespace(SentenceTransformer=lambda source: asked.append(source) or object())
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake)
    Embedder.load(model_dir)
    assert asked == [expected]


@pytest.mark.parametrize("name, reader", [("LABELER_MODEL_DIR", config.labeler_model_dir), ("EMBEDDER_MODEL_DIR", config.embedder_model_dir)])
def test_model_folder_settings_are_optional(monkeypatch, name, reader):
    monkeypatch.delenv(name, raising=False)
    assert reader() is None
    monkeypatch.setenv(name, "")
    assert reader() is None
    monkeypatch.setenv(name, "/app/models/labeler")
    assert reader() == "/app/models/labeler"
