"""Loads DistilBERT with a fresh 3-way head and runs three made-up issues through it, untrained.
Shows tokenization, padding, logits and the starting loss (about ln 3 for an untrained 3-class head).
"""

import math
import time

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL_NAME = "distilbert-base-uncased"
NUM_LABELS = 3

TEXTS = [  # different lengths on purpose, so padding is visible
    "App crashes on startup",
    "Add a dark mode option to the settings page so that it is easier on the eyes at night",
    "How do I configure the terminal font size?",
]
LABELS = [0, 1, 2]  # placeholders; the real label order is used from chunk 3 on


def pick_device():
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def count_parameters(model):
    total = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return total, trainable


def tokenize_batch(tokenizer, texts, max_length=64):
    return tokenizer(texts, padding=True, truncation=True,
                     max_length=max_length, return_tensors="pt")


def main():
    device = pick_device()
    print("device:", device, torch.cuda.get_device_name(0) if device.type == "cuda" else "")

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME, num_labels=NUM_LABELS)
    model.to(device)

    total, trainable = count_parameters(model)
    print(f"parameters: {total:,} total, {trainable:,} trainable")
    print(model.classifier, model.pre_classifier)

    batch = tokenize_batch(tokenizer, TEXTS)
    print("keys:", list(batch.keys()))
    print("input_ids shape:", tuple(batch["input_ids"].shape))
    for i, text in enumerate(TEXTS):
        print(i, tokenizer.convert_ids_to_tokens(batch["input_ids"][i]))
        print("  mask:", batch["attention_mask"][i].tolist())

    batch = {k: v.to(device) for k, v in batch.items()}
    labels = torch.tensor(LABELS, device=device)
    model.eval()
    with torch.no_grad():
        out = model(**batch, labels=labels)
    probs = torch.softmax(out.logits, dim=-1)
    print("logits shape:", tuple(out.logits.shape))
    print("logits:", out.logits.cpu().numpy().round(3))
    print("probs:", probs.cpu().numpy().round(3))
    print(f"loss {out.loss.item():.3f} vs ln 3 = {math.log(3):.3f}")

    for bs in (8, 32):
        x = tokenizer(["some issue text " * 10] * bs, padding="max_length",
                      truncation=True, max_length=128, return_tensors="pt").to(device)
        if device.type == "cuda":
            torch.cuda.synchronize()  # GPU calls are asynchronous; wait so the timer measures the work
        t0 = time.perf_counter()
        with torch.no_grad():
            model(**x)
        if device.type == "cuda":
            torch.cuda.synchronize()
        print(f"batch {bs}, length 128: {time.perf_counter() - t0:.3f}s")


if __name__ == "__main__":
    main()
