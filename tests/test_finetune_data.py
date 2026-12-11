"""Tests for the fine-tuning dataset: label ids, truncation, padding in the collate function and JSONL loading."""

import torch

from ml.finetune.data import IssueDataset, load_jsonl, make_collate


class StubTokenizer:
    pad_token_id = 0

    def __call__(self, titles, bodies, truncation, max_length):
        ids = []
        for t, b in zip(titles, bodies):
            seq = [101] + [5] * len(t) + [102] + [6] * len(b) + [102]
            ids.append(seq[:max_length])
        return {"input_ids": ids}


RECORDS = [
    {"title": "ab", "body": "cde", "label": "bug"},
    {"title": "a", "body": None, "label": "question"},
    {"title": "abcd", "body": "x" * 50, "label": "feature"},
]


def test_labels_and_length():
    ds = IssueDataset(RECORDS, StubTokenizer(), max_length=16)
    assert len(ds) == 3
    assert ds.labels == [0, 2, 1]


def test_truncation_respected():
    ds = IssueDataset(RECORDS, StubTokenizer(), max_length=16)
    assert max(len(x) for x in ds.input_ids) == 16


def test_collate_pads_to_longest_in_batch():
    ds = IssueDataset(RECORDS, StubTokenizer(), max_length=16)
    batch = make_collate(0)([ds[0], ds[1]])
    assert batch["input_ids"].shape == (2, 8)
    assert batch["attention_mask"][1].tolist() == [1, 1, 1, 1, 0, 0, 0, 0]
    assert batch["input_ids"][1, 4:].eq(0).all()
    assert batch["labels"].tolist() == [0, 2]
    assert batch["input_ids"].dtype == torch.long


def test_load_jsonl(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text('{"title": "t", "body": "b", "label": "bug"}\n\n', encoding="utf-8")
    assert load_jsonl(p) == [{"title": "t", "body": "b", "label": "bug"}]
