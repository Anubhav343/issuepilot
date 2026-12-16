"""Loads a Model B checkpoint and returns class probabilities for titles and bodies, in LABELS order.
Uses the same tokenization and padding as training, so served predictions match evaluated ones.
"""

import numpy as np
import torch
from transformers import AutoTokenizer

from ml.eval.metrics import LABELS
from ml.finetune.data import MAX_BODY_CHARS, make_collate
from ml.finetune.train import load_checkpoint, pick_device

MAX_LENGTH = 512


def load_b(checkpoint_dir, device=None):
    device = device or pick_device()
    tokenizer = AutoTokenizer.from_pretrained(checkpoint_dir)
    model = load_checkpoint(checkpoint_dir, device)
    model.eval()
    return model, tokenizer, device


def encode(tokenizer, titles, bodies, max_length=MAX_LENGTH):
    titles = [t or "" for t in titles]
    bodies = [(b or "")[:MAX_BODY_CHARS] for b in bodies]
    return tokenizer(titles, bodies, truncation="longest_first", max_length=max_length)["input_ids"]


@torch.no_grad()
def predict_proba_b(model, tokenizer, device, titles, bodies, batch_size=32):
    ids = encode(tokenizer, titles, bodies)
    collate = make_collate(tokenizer.pad_token_id)
    chunks = []
    for start in range(0, len(ids), batch_size):
        items = [{"input_ids": x, "label": 0} for x in ids[start:start + batch_size]]
        batch = collate(items)
        logits = model(input_ids=batch["input_ids"].to(device),
                       attention_mask=batch["attention_mask"].to(device)).logits
        chunks.append(torch.softmax(logits.float(), dim=-1).cpu().numpy())  # float32 softmax even if the model ran in half precision
    return np.concatenate(chunks) if chunks else np.zeros((0, len(LABELS)))
