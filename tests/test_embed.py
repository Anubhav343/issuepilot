"""Tests for the embedding helpers: text building, unit-length check, save and load, run folder names."""

import numpy as np
import pytest

from ml.retrieval.embed import (
    build_texts,
    check_unit_length,
    load_embeddings,
    run_dir,
    save_embeddings,
)


def row(number, title, body):
    return {"number": number, "title": title, "body": body}


def test_build_texts_keeps_row_order_and_uses_embedding_text():
    rows = [row(1, "First", "see https://x.io/a"), row(2, "Second", "body")]
    assert build_texts(rows, strip_template=False) == ["First see url", "Second body"]


def test_build_texts_strip_template_changes_the_text():
    rows = [row(1, "t", "<!-- hidden -->\nreal text")]
    assert build_texts(rows, strip_template=False) != build_texts(rows, strip_template=True)
    assert build_texts(rows, strip_template=True) == ["t real text"]


def test_unit_length_accepts_normalised_vectors():
    vectors = np.array([[1.0, 0.0], [0.6, 0.8]], dtype=np.float32)
    assert check_unit_length(vectors) < 1e-6


def test_unit_length_rejects_unnormalised_and_zero_vectors():
    with pytest.raises(ValueError):
        check_unit_length(np.array([[2.0, 0.0]], dtype=np.float32))
    with pytest.raises(ValueError):
        check_unit_length(np.array([[0.0, 0.0]], dtype=np.float32))


def test_save_and_load_roundtrip(tmp_path):
    vectors = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    save_embeddings(tmp_path / "run", vectors, [10, 20], {"model_key": "minilm"})
    loaded, numbers, meta = load_embeddings(tmp_path / "run")
    assert np.array_equal(loaded, vectors)
    assert numbers.tolist() == [10, 20]
    assert meta["model_key"] == "minilm"


def test_save_rejects_length_mismatch(tmp_path):
    with pytest.raises(ValueError):
        save_embeddings(tmp_path, np.zeros((2, 2), dtype=np.float32), [1], {})


def test_run_dir_names_are_distinct():
    names = {
        run_dir("minilm", False).name,
        run_dir("minilm", True).name,
        run_dir("bge", False).name,
        run_dir("minilm", False, limit=200).name,
    }
    assert len(names) == 4
