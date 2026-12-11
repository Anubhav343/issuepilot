"""Tests for map_labels: one class kept, mixed or unknown labels dropped."""

from ml.data.labels import LABEL_MAP, map_labels


def test_single_label_is_kept():
    assert map_labels(["bug", "verified"], LABEL_MAP) == "bug"


def test_two_labels_same_class_is_kept():
    assert map_labels(["*question", "*dev-question"], LABEL_MAP) == "question"


def test_two_classes_is_dropped():
    assert map_labels(["bug", "feature-request"], LABEL_MAP) is None


def test_no_known_label_is_dropped():
    assert map_labels(["verified"], LABEL_MAP) is None


def test_empty_list_is_dropped():
    assert map_labels([], LABEL_MAP) is None
