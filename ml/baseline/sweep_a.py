"""Sweeps class weight and C for Model A on val (template stripped) and prints macro-F1 and per-class F1.
Fits the vectorizer on train only; the test split is never read.
"""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score

from ml.baseline.model_a import build_texts
from ml.data.split_dataset import PROCESSED, read_rows
from ml.eval.metrics import LABELS


def main():
    train = read_rows(PROCESSED / "train.jsonl")
    val = read_rows(PROCESSED / "val.jsonl")
    y_train = [r["label"] for r in train]
    y_val = [r["label"] for r in val]

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=5, sublinear_tf=True)
    X_train = vec.fit_transform(build_texts(train, strip_template=True))
    X_val = vec.transform(build_texts(val, strip_template=True))

    print(f"{'class_weight':<14}{'C':>5}  {'macro-F1':>9}  bug / feature / question F1")
    for class_weight in ("balanced", None):
        for C in (0.3, 1.0, 2.0, 3.0, 5.0, 7.5):
            clf = LogisticRegression(C=C, class_weight=class_weight, max_iter=1000)
            clf.fit(X_train, y_train)
            pred = clf.predict(X_val)
            macro = f1_score(y_val, pred, labels=LABELS, average="macro", zero_division=0)
            per = f1_score(y_val, pred, labels=LABELS, average=None, zero_division=0)
            print(f"{str(class_weight):<14}{C:>5}  {macro:>9.3f}  " + " / ".join(f"{x:.3f}" for x in per))


if __name__ == "__main__":
    main()
