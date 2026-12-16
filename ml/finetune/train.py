"""Fine-tunes DistilBERT on issue labels: train and val JSONL in, best checkpoint and metrics.json out.
Checkpoints are chosen by val macro-F1 only, and the best one is reloaded and re-scored to prove the save works.
"""

import argparse
import json
import math
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import f1_score
from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                          get_linear_schedule_with_warmup)

from ml.eval.metrics import LABELS


@dataclass
class Config:
    model_name: str = "distilbert-base-uncased"
    max_length: int = 512
    batch_size: int = 16
    accum_steps: int = 1  # batches added up before each optimizer step
    lr: float = 2e-5
    epochs: int = 3
    warmup_ratio: float = 0.1
    weight_decay: float = 0.01
    max_grad_norm: float = 1.0
    patience: int = 2  # epochs without a val improvement before stopping
    seed: int = 42
    use_amp: bool = False  # mixed precision; only takes effect on a CUDA device


def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def pick_device():
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    total_loss, n = 0.0, 0
    preds, golds = [], []
    for batch in loader:
        batch = {k: v.to(device) for k, v in batch.items()}
        out = model(**batch)
        size = batch["labels"].shape[0]
        total_loss += out.loss.item() * size
        n += size
        preds.extend(out.logits.argmax(dim=-1).tolist())
        golds.extend(batch["labels"].tolist())
    ids = list(range(len(LABELS)))
    per_class = f1_score(golds, preds, labels=ids, average=None, zero_division=0)
    return {
        "loss": total_loss / n,
        "macro_f1": float(f1_score(golds, preds, labels=ids, average="macro", zero_division=0)),
        "accuracy": float(np.mean(np.array(preds) == np.array(golds))),
        "f1_per_class": {name: float(f) for name, f in zip(LABELS, per_class)},
        "preds": preds,
        "golds": golds,
    }


def make_optimizer(model, cfg):
    decay, no_decay = [], []
    for name, p in model.named_parameters():
        (no_decay if ("bias" in name or "LayerNorm" in name) else decay).append(p)  # biases and norm weights are not decayed
    groups = [{"params": decay, "weight_decay": cfg.weight_decay},
              {"params": no_decay, "weight_decay": 0.0}]
    return torch.optim.AdamW(groups, lr=cfg.lr)


def save_checkpoint(model, tokenizer, path, meta):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(path)
    if tokenizer is not None:
        tokenizer.save_pretrained(path)
    (path / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def load_checkpoint(path, device):
    model = AutoModelForSequenceClassification.from_pretrained(path)
    return model.to(device)


def train(model, train_loader, val_loader, cfg, device, out_dir, tokenizer=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    set_seed(cfg.seed)
    model.to(device)

    optimizer = make_optimizer(model, cfg)
    updates_per_epoch = math.ceil(len(train_loader) / cfg.accum_steps)
    total_steps = updates_per_epoch * cfg.epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer, int(cfg.warmup_ratio * total_steps), total_steps)
    amp = cfg.use_amp and device.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=amp)

    history, best_f1, bad_epochs = [], -1.0, 0
    for epoch in range(1, cfg.epochs + 1):
        model.train()
        t0 = time.perf_counter()
        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats()
        loss_sum, seen = 0.0, 0
        optimizer.zero_grad()
        for i, batch in enumerate(train_loader):
            batch = {k: v.to(device) for k, v in batch.items()}
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=amp):
                loss = model(**batch).loss
            scaler.scale(loss / cfg.accum_steps).backward()
            last = i + 1 == len(train_loader)
            if (i + 1) % cfg.accum_steps == 0 or last:  # the last partial group still gets an update
                scaler.unscale_(optimizer)  # clip real gradient values, not loss-scaled ones
                torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                optimizer.zero_grad()
            size = batch["labels"].shape[0]
            loss_sum += loss.item() * size
            seen += size

        val = evaluate(model, val_loader, device)
        row = {"epoch": epoch, "train_loss": loss_sum / seen, "val_loss": val["loss"],
               "val_macro_f1": val["macro_f1"], "val_accuracy": val["accuracy"],
               "val_f1_per_class": val["f1_per_class"], "seconds": time.perf_counter() - t0,
               "peak_gpu_gb": (torch.cuda.max_memory_allocated() / 1e9
                               if device.type == "cuda" else None)}
        history.append(row)
        print(f"epoch {epoch}: train_loss {row['train_loss']:.4f} val_loss {row['val_loss']:.4f} "
              f"val_macro_f1 {row['val_macro_f1']:.4f} ({row['seconds']:.0f}s)")

        if val["macro_f1"] > best_f1:
            best_f1, bad_epochs = val["macro_f1"], 0
            save_checkpoint(model, tokenizer, out_dir / "best",
                            {"epoch": epoch, "val_macro_f1": best_f1, "config": asdict(cfg)})
        else:
            bad_epochs += 1
            if bad_epochs >= cfg.patience:
                print(f"early stop: no improvement for {bad_epochs} epochs")
                break

    (out_dir / "metrics.json").write_text(
        json.dumps({"config": asdict(cfg), "history": history, "best_val_macro_f1": best_f1},
                   indent=2), encoding="utf-8")
    return history, best_f1


def main():
    from ml.finetune.data import IssueDataset, load_jsonl, make_loader

    ap = argparse.ArgumentParser()
    ap.add_argument("--train-path", default="data/processed/train.jsonl")
    ap.add_argument("--val-path", default="data/processed/val.jsonl")
    ap.add_argument("--subset", type=int, default=0, help="train issues to use; 0 = all")
    ap.add_argument("--val-subset", type=int, default=0, help="0 = all")
    ap.add_argument("--max-length", type=int, default=512)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--accum-steps", type=int, default=1)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--out", default="artifacts/run")
    args = ap.parse_args()

    cfg = Config(max_length=args.max_length, batch_size=args.batch_size,
                 accum_steps=args.accum_steps, epochs=args.epochs, lr=args.lr,
                 seed=args.seed, use_amp=args.amp)
    device = pick_device()
    print("device:", device)

    rng = random.Random(cfg.seed)
    train_recs = load_jsonl(args.train_path)
    val_recs = load_jsonl(args.val_path)
    if args.subset:
        train_recs = rng.sample(train_recs, min(args.subset, len(train_recs)))
    if args.val_subset:
        val_recs = rng.sample(val_recs, min(args.val_subset, len(val_recs)))
    print(f"train {len(train_recs)} issues, val {len(val_recs)} issues")

    tok = AutoTokenizer.from_pretrained(cfg.model_name)
    train_ds = IssueDataset(train_recs, tok, cfg.max_length)
    val_ds = IssueDataset(val_recs, tok, cfg.max_length)
    train_loader = make_loader(train_ds, tok, cfg.batch_size, shuffle=True, seed=cfg.seed)
    val_loader = make_loader(val_ds, tok, cfg.batch_size, shuffle=False)

    set_seed(cfg.seed)
    model = AutoModelForSequenceClassification.from_pretrained(
        cfg.model_name, num_labels=len(LABELS))

    history, best = train(model, train_loader, val_loader, cfg, device, args.out, tokenizer=tok)

    reloaded = load_checkpoint(Path(args.out) / "best", device)
    again = evaluate(reloaded, val_loader, device)["macro_f1"]
    print(f"best val macro-F1 {best:.4f}; reloaded checkpoint scores {again:.4f}")
    assert abs(again - best) < 1e-6, "checkpoint reload does not reproduce the score!"
    print("reload test passed")


if __name__ == "__main__":
    main()
