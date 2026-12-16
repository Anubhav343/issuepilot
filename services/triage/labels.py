"""Maps the model's class names to the label names a repository uses on GitHub: the only place the two vocabularies meet.
The model, predictions and dry-run rows keep the class names; only the post to GitHub translates.
"""

LABEL_NAMES = {"bug": "bug", "feature": "enhancement", "question": "question"}  # GitHub's default label set for a new repository


def github_label(model_label: str) -> str:
    return LABEL_NAMES[model_label]
