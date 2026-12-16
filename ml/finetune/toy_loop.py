"""A hand-written training loop on three 2-D Gaussian blobs, to show forward, loss, backward and step in miniature.
Includes a small autograd demo of gradient accumulation; seeded so every run gives the same numbers.
"""

import math

import torch
from sklearn.metrics import f1_score
from torch import nn

CENTERS = torch.tensor([[-2.0, 0.0], [2.0, 0.0], [0.0, 3.0]])


def make_toy_data(n_per_class=100, spread=1.0, seed=0):
    g = torch.Generator().manual_seed(seed)
    xs, ys = [], []
    for label, center in enumerate(CENTERS):
        noise = torch.randn(n_per_class, 2, generator=g) * spread
        xs.append(center + noise)
        ys.append(torch.full((n_per_class,), label, dtype=torch.int64))
    X = torch.cat(xs)
    y = torch.cat(ys)
    order = torch.randperm(len(y), generator=g)
    return X[order], y[order]


def split(X, y, val_fraction=0.2):
    n_val = int(len(y) * val_fraction)
    return X[:-n_val], y[:-n_val], X[-n_val:], y[-n_val:]


def train(model, X, y, lr=0.1, epochs=20, batch_size=32, seed=0, loss_fn=None):
    loss_fn = loss_fn or nn.CrossEntropyLoss()
    optimizer = torch.optim.SGD(model.parameters(), lr=lr)
    g = torch.Generator().manual_seed(seed)
    history = []

    model.train()
    for _ in range(epochs):
        order = torch.randperm(len(y), generator=g)
        total, seen = 0.0, 0
        for start in range(0, len(y), batch_size):
            idx = order[start:start + batch_size]
            xb, yb = X[idx], y[idx]

            logits = model(xb)
            loss = loss_fn(logits, yb)
            optimizer.zero_grad()  # gradients add up across backward() calls unless cleared
            loss.backward()
            optimizer.step()

            total += loss.item() * len(idx)
            seen += len(idx)
        history.append(total / seen)
    return history


def evaluate(model, X, y):
    model.eval()
    with torch.no_grad():
        preds = model(X).argmax(dim=1)
    accuracy = (preds == y).float().mean().item()
    macro_f1 = f1_score(y.numpy(), preds.numpy(), average="macro")
    return {"accuracy": accuracy, "macro_f1": macro_f1}


def autograd_demo():
    w = torch.tensor(3.0, requires_grad=True)
    ((w - 5) ** 2).backward()
    first = w.grad.item()
    ((w - 5) ** 2).backward()
    accumulated = w.grad.item()
    w.grad.zero_()
    ((w - 5) ** 2).backward()
    cleared = w.grad.item()
    stepped = w.item() - 0.1 * cleared
    return {"first": first, "accumulated": accumulated,
            "cleared": cleared, "after_step": stepped}


def main():
    print("autograd demo:", autograd_demo())

    torch.manual_seed(0)
    X, y = make_toy_data()
    X_train, y_train, X_val, y_val = split(X, y)
    print("shapes:", tuple(X_train.shape), tuple(y_train.shape),
          "| dtypes:", X_train.dtype, y_train.dtype)

    model = nn.Linear(2, 3)
    with torch.no_grad():
        start_loss = nn.CrossEntropyLoss()(model(X_train), y_train).item()
    print(f"loss before training: {start_loss:.3f}  (ln 3 = {math.log(3):.3f})")

    history = train(model, X_train, y_train)
    for epoch, loss in enumerate(history, start=1):
        print(f"epoch {epoch:2d}  loss {loss:.3f}")

    print("validation:", evaluate(model, X_val, y_val))


if __name__ == "__main__":
    main()
