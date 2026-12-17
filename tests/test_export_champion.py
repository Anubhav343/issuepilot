"""Tests for the champion export with a fake registry and downloader: folder contents, the version record, re-export and the overwrite guard."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ml.serving import export_champion as export


@pytest.fixture
def fake_registry(monkeypatch):
    calls = []

    class FakeClient:
        def get_model_version_by_alias(self, name, alias):
            return SimpleNamespace(version=3)

    def fake_download(artifact_uri, dst_path):
        calls.append(artifact_uri)
        model = Path(dst_path) / "labeler"
        model.mkdir()
        (model / "MLmodel").write_text("flavors: {}")
        (model / "model.pkl").write_text("weights")
        return dst_path

    monkeypatch.setattr(export, "MlflowClient", FakeClient)
    monkeypatch.setattr(export.mlflow, "set_tracking_uri", lambda uri: None)
    monkeypatch.setattr(export.mlflow.artifacts, "download_artifacts", fake_download)
    return calls


def test_export_writes_the_model_files_and_the_version_record(tmp_path, fake_registry):
    out = tmp_path / "labeler"
    record = export.export_champion(out)
    assert record == {"name": "issuepilot-labeler", "alias": "champion", "version": "3"}
    assert json.loads((out / "registry.json").read_text()) == record
    assert (out / "MLmodel").exists() and (out / "model.pkl").exists()
    assert fake_registry == ["models:/issuepilot-labeler/3"]


def test_a_second_export_replaces_the_first(tmp_path, fake_registry):
    out = tmp_path / "labeler"
    export.export_champion(out)
    (out / "stale.txt").write_text("old")
    export.export_champion(out)
    assert not (out / "stale.txt").exists()
    assert (out / "MLmodel").exists()


def test_a_folder_the_script_did_not_make_is_left_alone(tmp_path, fake_registry):
    out = tmp_path / "labeler"
    out.mkdir()
    (out / "notes.txt").write_text("mine")
    with pytest.raises(RuntimeError, match="not made by this script"):
        export.export_champion(out)
    assert (out / "notes.txt").read_text() == "mine"


def test_folder_size_adds_up_nested_files(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "one.bin").write_bytes(b"12345")
    (tmp_path / "two.bin").write_bytes(b"123")
    assert export.folder_size(tmp_path) == 8
