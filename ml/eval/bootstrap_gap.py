"""Paired bootstrap of the macro-F1 gap between Model B and Model A on the saved test predictions.
B becomes champion only if the whole 95% interval for B minus A is above zero; a tie keeps A.
"""

from pathlib import Path

import numpy as np

from ml.eval.metrics import LABELS

N_RESAMPLES = 10_000
INTERVAL = 95  # percent
SEED = 42
BATCH = 500  # resamples per batch, to bound memory
PREDICTIONS = Path("artifacts/test_predictions.npz")


def _masks(y_true, y_pred, n_classes=len(LABELS)):
    true_k = np.stack([y_true == k for k in range(n_classes)])
    pred_k = np.stack([y_pred == k for k in range(n_classes)])
    return true_k, pred_k, true_k & pred_k


def _macro_f1(masks, idx):
    true_k, pred_k, both_k = masks
    f1s = []
    for k in range(true_k.shape[0]):
        true_n = true_k[k][idx].sum(axis=1)
        pred_n = pred_k[k][idx].sum(axis=1)
        both_n = both_k[k][idx].sum(axis=1)
        denom = true_n + pred_n
        f1s.append(np.where(denom > 0, 2 * both_n / np.maximum(denom, 1), 0.0))
    return np.mean(f1s, axis=0)


def paired_bootstrap(y_true, pred_a, pred_b, n_resamples=N_RESAMPLES, seed=SEED, interval=INTERVAL):
    y_true, pred_a, pred_b = (np.asarray(x) for x in (y_true, pred_a, pred_b))
    n = len(y_true)
    assert len(pred_a) == n and len(pred_b) == n, "predictions and labels differ in length"
    masks_a, masks_b = _masks(y_true, pred_a), _masks(y_true, pred_b)

    rng = np.random.default_rng(seed)
    gaps, done = [], 0
    while done < n_resamples:
        size = min(BATCH, n_resamples - done)
        idx = rng.integers(0, n, size=(size, n))  # one resample drives both models, so the gap is paired
        gaps.append(_macro_f1(masks_b, idx) - _macro_f1(masks_a, idx))
        done += size
    gaps = np.concatenate(gaps)

    tail = (100 - interval) / 2
    low, high = np.percentile(gaps, [tail, 100 - tail])
    everything = np.arange(n)[None, :]  # all rows once, in order: the observed F1
    f1_a = float(_macro_f1(masks_a, everything)[0])
    f1_b = float(_macro_f1(masks_b, everything)[0])
    return {
        "n_issues": n, "n_resamples": n_resamples, "interval": interval,
        "f1_a": f1_a, "f1_b": f1_b, "gap": f1_b - f1_a,
        "low": float(low), "high": float(high),
        "share_b_better": float((gaps > 0).mean()),
        "champion": "B" if low > 0 else "A",
    }


def main():
    if not PREDICTIONS.exists():
        print(f"{PREDICTIONS} not found. Score the test set first.")
        return
    saved = np.load(PREDICTIONS)
    r = paired_bootstrap(saved["y_true"], saved["probs_a"].argmax(axis=1), saved["probs_b"].argmax(axis=1))
    print(f"{r['n_issues']:,} test issues, {r['n_resamples']:,} paired resamples, seed {SEED}")
    print(f"Model A macro-F1 {r['f1_a']:.4f} | Model B macro-F1 {r['f1_b']:.4f} | gap (B - A) {r['gap']:+.4f}")
    print(f"{r['interval']}% interval for the gap: [{r['low']:+.4f}, {r['high']:+.4f}]")
    print(f"B beat A in {r['share_b_better']:.1%} of resamples")
    if r["champion"] == "B":
        print("Rule met: the whole interval is above zero. B becomes champion.")
    else:
        print("Rule not met: the interval reaches zero or below. A stays champion.")
    print("No alias has been changed. That is a separate, deliberate step.")


if __name__ == "__main__":
    main()
