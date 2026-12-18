"""Tests for the model-quality gate with a fake model and temporary files: scoring, the floor comparison and the fixture hash check."""

import json

import pandas as pd
import pytest

from ml.eval import gate
from ml.eval.metrics import LABELS

ROWS = [{"number": i, "title": label, "body": "", "label": label} for i, label in enumerate(LABELS * 4)]


class EchoModel:
    def __init__(self, flips=0):
        self.flips = flips

    def predict(self, frame):
        rows = []
        for i, title in enumerate(frame["title"]):
            hot = LABELS.index(title)
            if i < self.flips:
                hot = (hot + 1) % len(LABELS)
            rows.append([1.0 if j == hot else 0.0 for j in range(len(LABELS))])
        return pd.DataFrame(rows, columns=LABELS)


@pytest.fixture
def gate_files(tmp_path, monkeypatch):
    fixture = tmp_path / "fixture.jsonl"
    fixture.write_text("\n".join(json.dumps(row) for row in ROWS) + "\n", encoding="utf-8")
    model_dir = tmp_path / "labeler"
    model_dir.mkdir()
    (model_dir / "registry.json").write_text(json.dumps({"name": "issuepilot-labeler", "alias": "champion", "version": "1"}))
    floor = tmp_path / "floor.json"
    monkeypatch.setattr(gate, "FIXTURE", fixture)
    monkeypatch.setattr(gate, "FLOOR", floor)
    monkeypatch.setattr(gate, "MODEL_DIR", model_dir)

    def write_floor(value, sha=None):
        floor.write_text(json.dumps({"baseline": "issuepilot-labeler@baseline version 1", "floor_macro_f1": value,
                                     "fixture_sha256": sha or gate.rows_sha256(ROWS)}))

    return write_floor


def test_macro_f1_is_one_for_a_perfect_model_and_lower_after_flips():
    assert gate.macro_f1(EchoModel(), ROWS) == pytest.approx(1.0)
    assert gate.macro_f1(EchoModel(flips=3), ROWS) < 1.0


def test_a_score_passes_at_the_floor_and_fails_below_it():
    assert gate.passes(0.8, 0.8)
    assert not gate.passes(0.79, 0.8)


def test_the_hash_ignores_line_endings_and_changes_with_content(tmp_path):
    lines = [json.dumps(row) for row in ROWS]
    lf, crlf = tmp_path / "lf.jsonl", tmp_path / "crlf.jsonl"
    lf.write_bytes(("\n".join(lines) + "\n").encode())
    crlf.write_bytes(("\r\n".join(lines) + "\r\n").encode())
    assert gate.rows_sha256(gate.read_fixture(lf)) == gate.rows_sha256(gate.read_fixture(crlf))
    assert gate.rows_sha256(ROWS) != gate.rows_sha256(ROWS[:-1])


def test_main_passes_when_the_champion_matches_the_floor(gate_files, monkeypatch):
    gate_files(1.0)
    monkeypatch.setattr("mlflow.pyfunc.load_model", lambda path: EchoModel())
    assert gate.main() == 0


def test_main_fails_when_the_champion_is_below_the_floor(gate_files, monkeypatch):
    gate_files(1.0)
    monkeypatch.setattr("mlflow.pyfunc.load_model", lambda path: EchoModel(flips=3))
    assert gate.main() == 1


def test_main_fails_before_scoring_when_the_fixture_does_not_match_its_hash(gate_files, monkeypatch):
    gate_files(0.0, sha="0" * 64)

    def must_not_load(path):
        raise AssertionError("the model must not be loaded")

    monkeypatch.setattr("mlflow.pyfunc.load_model", must_not_load)
    assert gate.main() == 1
