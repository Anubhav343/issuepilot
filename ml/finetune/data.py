"""Turns issue rows into tokenized tensors for Model B: JSONL records in, padded batches out.
Title and body are encoded as a pair and truncated together; bodies are capped before tokenizing.
"""

import json
from pathlib import Path

import torch
from torch.utils.data import DataLoader, Dataset

from ml.eval.metrics import LABELS

LABEL_TO_ID = {name: i for i, name in enumerate(LABELS)}
MAX_BODY_CHARS = 20_000  # caps pathological bodies before tokenizing; far above the 512-token window


def load_jsonl(path):
    records = []
    with open(Path(path), encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


class IssueDataset(Dataset):

    def __init__(self, records, tokenizer, max_length):
        titles = [r["title"] or "" for r in records]
        bodies = [(r["body"] or "")[:MAX_BODY_CHARS] for r in records]
        enc = tokenizer(titles, bodies, truncation="longest_first", max_length=max_length)
        self.input_ids = enc["input_ids"]
        self.labels = [LABEL_TO_ID[r["label"]] for r in records]

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, i):
        return {"input_ids": self.input_ids[i], "label": self.labels[i]}


def make_collate(pad_token_id):
    def collate(items):
        longest = max(len(it["input_ids"]) for it in items)
        ids = torch.full((len(items), longest), pad_token_id, dtype=torch.long)
        mask = torch.zeros((len(items), longest), dtype=torch.long)
        for row, it in enumerate(items):
            n = len(it["input_ids"])
            ids[row, :n] = torch.tensor(it["input_ids"], dtype=torch.long)
            mask[row, :n] = 1
        labels = torch.tensor([it["label"] for it in items], dtype=torch.long)
        return {"input_ids": ids, "attention_mask": mask, "labels": labels}
    return collate


def make_loader(dataset, tokenizer, batch_size, shuffle, seed=0):
    g = torch.Generator()
    g.manual_seed(seed)  # same shuffle order on every run with the same seed
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle, generator=g,
                      collate_fn=make_collate(tokenizer.pad_token_id))
