"""
Run from D:\\issuepilot, for example:
    python -m ml.retrieval.embed --model minilm --limit 200      (quick smoke test)
    python -m ml.retrieval.embed --model minilm                  (full pool)
    python -m ml.retrieval.embed --model minilm --strip-template (same, boilerplate removed)
    python -m ml.retrieval.embed --model bge

Output folder: data/embeddings/<model>[-stripped]/
    vectors.npy   float32, shape (n_issues, dim), every row has length 1
    numbers.npy   issue number of each row, same order as vectors.npy
    meta.json     model id, max_seq_length, dim, strip_template, library versions
"""
import argparse
import json
import random
from pathlib import Path

import numpy as np

from ml.data.split_dataset import PROCESSED, read_rows
from ml.data.text import embedding_text

POOL_FILE = PROCESSED / "pool.jsonl"
OUT_ROOT = Path("data") / "embeddings"

MODELS = {
    "minilm": "sentence-transformers/all-MiniLM-L6-v2",
    "bge": "BAAI/bge-small-en-v1.5",
}


def build_texts(rows, strip_template):
    return [embedding_text(r["title"], r["body"], strip_template) for r in rows]


def run_dir(model_key, strip_template, limit=None):
    name = model_key + ("-stripped" if strip_template else "")
    if limit:
        name += f"-limit{limit}"
    return OUT_ROOT / name


def check_unit_length(vectors, tolerance=1e-3):
    norms = np.linalg.norm(vectors, axis=1)
    worst = float(np.abs(norms - 1.0).max())
    if worst > tolerance:
        raise ValueError(f"vectors are not normalised: worst |length - 1| = {worst:.4f}")
    return worst


def save_embeddings(out_dir, vectors, numbers, meta):
    out_dir.mkdir(parents=True, exist_ok=True)
    if len(vectors) != len(numbers):
        raise ValueError("vectors and numbers must have the same length")
    np.save(out_dir / "vectors.npy", np.asarray(vectors, dtype=np.float32))
    np.save(out_dir / "numbers.npy", np.asarray(numbers, dtype=np.int64))
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def load_embeddings(out_dir):
    vectors = np.load(out_dir / "vectors.npy")
    numbers = np.load(out_dir / "numbers.npy")
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    return vectors, numbers, meta


def truncation_report(model, texts, sample_size=5000):
    random.seed(0)
    sample = random.sample(texts, min(sample_size, len(texts)))
    ids = model.tokenizer(sample, add_special_tokens=True, truncation=False, verbose=False)["input_ids"]
    lengths = np.array([len(x) for x in ids])
    limit = model.max_seq_length
    return {
        "sample_size": len(sample),
        "max_seq_length": int(limit),
        "median_tokens": int(np.median(lengths)),
        "p90_tokens": int(np.percentile(lengths, 90)),
        "share_over_limit": float((lengths > limit).mean()),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=sorted(MODELS), required=True)
    parser.add_argument("--strip-template", action="store_true")
    parser.add_argument("--limit", type=int, default=None, help="only the first N pool rows (smoke test)")
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()

    if not POOL_FILE.exists():
        raise SystemExit(f"{POOL_FILE} not found. Run python -m ml.retrieval.build_pool first.")

    import sentence_transformers
    import torch
    from sentence_transformers import SentenceTransformer

    rows = read_rows(POOL_FILE)
    if args.limit:
        rows = rows[: args.limit]
    texts = build_texts(rows, args.strip_template)

    model = SentenceTransformer(MODELS[args.model])
    print(f"model {MODELS[args.model]}  device {model.device}  max_seq_length {model.max_seq_length}")
    report = truncation_report(model, texts)
    print(
        f"tokens per issue (sample of {report['sample_size']}): median {report['median_tokens']}, "
        f"90th percentile {report['p90_tokens']}, over the {report['max_seq_length']}-token window: "
        f"{report['share_over_limit']:.1%}"
    )

    vectors = model.encode(
        texts,
        batch_size=args.batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    )
    worst = check_unit_length(vectors)

    meta = {
        "model_id": MODELS[args.model],
        "model_key": args.model,
        "dim": int(vectors.shape[1]),
        "max_seq_length": int(model.max_seq_length),
        "strip_template": args.strip_template,
        "n_issues": int(len(rows)),
        "pool_file": str(POOL_FILE),
        "sentence_transformers": sentence_transformers.__version__,
        "torch": torch.__version__,
        "truncation": report,
    }
    out_dir = run_dir(args.model, args.strip_template, args.limit)
    save_embeddings(out_dir, vectors, [r["number"] for r in rows], meta)
    print(f"saved {vectors.shape} to {out_dir}  (worst |length - 1| = {worst:.6f})")


if __name__ == "__main__":
    main()
