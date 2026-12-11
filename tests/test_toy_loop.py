"""Tests for the toy training loop: data shapes, starting loss, autograd numbers, learning and reproducibility."""

import math

import torch
from torch import nn

from ml.finetune.toy_loop import (
    autograd_demo,
    evaluate,
    make_toy_data,
    split,
    train,
)


def test_data_shapes_and_dtypes():
    X, y = make_toy_data(n_per_class=10)
    assert X.shape == (30, 2) and X.dtype == torch.float32
    assert y.shape == (30,) and y.dtype == torch.int64
    assert set(y.tolist()) == {0, 1, 2}


def test_zero_weights_give_loss_ln3():
    X, y = make_toy_data(n_per_class=10)
    model = nn.Linear(2, 3)
    with torch.no_grad():
        model.weight.zero_()
        model.bias.zero_()
        loss = nn.CrossEntropyLoss()(model(X), y).item()
    assert math.isclose(loss, math.log(3), rel_tol=1e-5)


def test_autograd_demo_matches_the_hand_calculation():
    out = autograd_demo()
    assert out["first"] == -4.0
    assert out["accumulated"] == -8.0
    assert out["cleared"] == -4.0
    assert math.isclose(out["after_step"], 3.4, rel_tol=1e-6)


def test_training_reduces_the_loss():
    X, y = make_toy_data()
    X_train, y_train, _, _ = split(X, y)
    torch.manual_seed(0)
    history = train(nn.Linear(2, 3), X_train, y_train, epochs=20)
    assert history[-1] < history[0] * 0.5


def test_model_generalises_to_unseen_points():
    X, y = make_toy_data()
    X_train, y_train, X_val, y_val = split(X, y)
    torch.manual_seed(0)
    model = nn.Linear(2, 3)
    train(model, X_train, y_train, epochs=20)
    scores = evaluate(model, X_val, y_val)
    assert scores["accuracy"] > 0.8
    assert scores["macro_f1"] > 0.8


def test_overfit_one_tiny_batch():
    X, y = make_toy_data(n_per_class=6, spread=0.1)
    torch.manual_seed(0)
    history = train(nn.Linear(2, 3), X, y, lr=0.5, epochs=200, batch_size=18)
    assert history[-1] < 0.05


def test_same_seed_gives_the_same_losses():
    X, y = make_toy_data()
    X_train, y_train, _, _ = split(X, y)

    def run():
        torch.manual_seed(0)
        return train(nn.Linear(2, 3), X_train, y_train, epochs=5, seed=1)

    assert run() == run()
