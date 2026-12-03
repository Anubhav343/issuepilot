import json
import math

import torch
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, DistilBertConfig, DistilBertForSequenceClassification

from ml.finetune.data import make_collate
from ml.finetune.train import Config, evaluate, load_checkpoint, save_checkpoint, train


def tiny_model(seed=0):
    torch.manual_seed(seed)
    cfg = DistilBertConfig(vocab_size=100, dim=32, n_layers=2, n_heads=2, hidden_dim=64,
                           max_position_embeddings=32, num_labels=3,
                           dropout=0.0, attention_dropout=0.0, seq_classif_dropout=0.0)
    return DistilBertForSequenceClassification(cfg)


def easy_items(n_per_class=30, seed=0):
    """Class c always has token 10+c in position 1, so it is trivially learnable."""
    g = torch.Generator().manual_seed(seed)
    items = []
    for c in range(3):
        for _ in range(n_per_class):
            filler = torch.randint(20, 90, (6,), generator=g).tolist()
            items.append({"input_ids": [1, 10 + c] + filler, "label": c})
    return items


def loader(items, shuffle=False, batch_size=16):
    g = torch.Generator().manual_seed(0)
    return DataLoader(items, batch_size=batch_size, shuffle=shuffle, generator=g,
                      collate_fn=make_collate(0))


def test_initial_loss_near_ln3():
    model = tiny_model()
    out = evaluate(model, loader(easy_items()), torch.device("cpu"))
    assert abs(out["loss"] - math.log(3)) < 0.3


def test_training_learns_easy_task(tmp_path):
    items = easy_items()
    cfg = Config(lr=5e-3, epochs=8, patience=8, warmup_ratio=0.1)
    hist, best = train(tiny_model(), loader(items, True), loader(items), cfg,
                       torch.device("cpu"), tmp_path)
    assert hist[-1]["train_loss"] < hist[0]["train_loss"]
    assert best > 0.9


def test_early_stopping(tmp_path):
    items = easy_items()
    cfg = Config(lr=0.0, epochs=10, patience=2)    
    hist, _ = train(tiny_model(), loader(items, True), loader(items), cfg,
                    torch.device("cpu"), tmp_path)
    assert len(hist) == 3                          


def test_metrics_file_and_checkpoint_roundtrip(tmp_path):
    items = easy_items()
    model = tiny_model()
    cfg = Config(lr=5e-3, epochs=2, patience=2)
    train(model, loader(items, True), loader(items), cfg, torch.device("cpu"), tmp_path)
    data = json.loads((tmp_path / "metrics.json").read_text())
    assert len(data["history"]) == 2 and "best_val_macro_f1" in data
    best = load_checkpoint(tmp_path / "best", torch.device("cpu"))
    again = evaluate(best, loader(items), torch.device("cpu"))["macro_f1"]
    assert abs(again - data["best_val_macro_f1"]) < 1e-6


def test_save_and_reload_same_logits(tmp_path):
    model = tiny_model().eval()
    save_checkpoint(model, None, tmp_path / "ck", {"note": "x"})
    back = AutoModelForSequenceClassification.from_pretrained(tmp_path / "ck").eval()
    x = torch.tensor([[1, 10, 30, 31, 32]])
    with torch.no_grad():
        assert torch.allclose(model(input_ids=x).logits, back(input_ids=x).logits, atol=1e-6)


def test_accumulation_matches_big_batch(tmp_path):
    items = easy_items()              
    items = items[:80]                       
    cpu = torch.device("cpu")
    a, b = tiny_model(), tiny_model()
    train(a, loader(items, batch_size=16), loader(items), Config(lr=1e-3, epochs=1, accum_steps=1),
          cpu, tmp_path / "a")
    train(b, loader(items, batch_size=8), loader(items), Config(lr=1e-3, epochs=1, accum_steps=2),
          cpu, tmp_path / "b")
    for pa, pb in zip(a.parameters(), b.parameters()):
        assert torch.allclose(pa, pb, atol=1e-4)