"""Tests for the class-to-GitHub-label map: every model class has a name, and feature is posted as enhancement."""

from ml.eval.metrics import LABELS
from services.triage.labels import LABEL_NAMES, github_label


def test_every_model_class_has_a_github_label():
    assert set(LABEL_NAMES) == set(LABELS)


def test_feature_is_posted_as_enhancement():
    assert github_label("feature") == "enhancement"
    assert github_label("bug") == "bug"
    assert github_label("question") == "question"
