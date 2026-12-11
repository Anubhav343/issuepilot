"""Model A: TF-IDF (1-2 grams) plus logistic regression; train and val rows in, val report and top words out.
build_texts and build_model are the shared entry points, so every script builds Model A the same way.
"""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from ml.data.split_dataset import PROCESSED, read_rows
from ml.data.text import clean_text
from ml.eval.metrics import evaluate


def build_texts(rows, strip_template):
    return [clean_text(r["title"], r["body"], strip_template=strip_template) for r in rows]


def build_model(C=1.0, class_weight="balanced"):
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=5,
            sublinear_tf=True,
        )),
        ("clf", LogisticRegression(
            C=C,
            class_weight=class_weight,
            max_iter=1000,
        )),
    ])


def show_top_words(model, n=15):
    words = model.named_steps["tfidf"].get_feature_names_out()
    clf = model.named_steps["clf"]
    for i, label in enumerate(clf.classes_):
        top = clf.coef_[i].argsort()[::-1][:n]
        print(f"  top words for '{label}': " + ", ".join(words[j] for j in top))


def main():
    train = read_rows(PROCESSED / "train.jsonl")
    val = read_rows(PROCESSED / "val.jsonl")
    y_train = [r["label"] for r in train]
    y_val = [r["label"] for r in val]

    for strip in (False, True):
        name = "template STRIPPED" if strip else "template KEPT"
        print(f"\n########## {name} ##########")

        X_train = build_texts(train, strip)
        X_val = build_texts(val, strip)

        model = build_model()
        model.fit(X_train, y_train)
        y_pred = model.predict(X_val)

        evaluate(y_val, y_pred, name=f"Model A, {name} (val)")
        show_top_words(model)


if __name__ == "__main__":
    main()
