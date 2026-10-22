from sklearn.metrics import classification_report, confusion_matrix, f1_score

LABELS = ["bug", "feature", "question"]

def evaluate(y_true, y_pred, name=""):

    macro_f1 = f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)

    print(f"\n=== {name} ===")
    print(f"macro-F1: {macro_f1:.3f}")

    print(classification_report(y_true, y_pred, labels=LABELS, digits=3, zero_division=0))

    print("confusion matrix (rows = true, columns = predicted; order: bug, feature, question)")
    print(confusion_matrix(y_true, y_pred, labels=LABELS))
    return macro_f1

