"""Tests for the audit sampler: band edges, labels, capped reproducible sampling and snippets."""

from ml.retrieval.audit_sample import BANDS, band_index, band_label, sample_per_band, snippet


def item(query, score):
    return {"kind": "not-labeled", "score": score, "query": query, "query_row": query, "match": 0}


def test_band_edges():
    assert band_index(0.89) is None
    assert band_index(0.90) == 0
    assert band_index(0.95) == 1
    assert band_index(0.98) == 2
    assert band_index(0.99) == 3
    assert band_index(1.0) == 3


def test_band_labels():
    assert band_label(0) == "0.90 to 0.95"
    assert band_label(len(BANDS) - 1) == ">= 0.99"


def test_sampling_is_capped_and_reproducible():
    items = [item(i, 0.96) for i in range(100)] + [item(1000 + i, 0.991) for i in range(5)]
    first = sample_per_band(items, per_band=10, seed=1)
    second = sample_per_band(items, per_band=10, seed=1)
    assert first[1][0] == 100 and len(first[1][1]) == 10
    assert first[3][0] == 5 and len(first[3][1]) == 5
    assert [s["query"] for s in first[1][1]] == [s["query"] for s in second[1][1]]
    assert first[0] == (0, [])


def test_scores_below_the_lowest_band_are_ignored():
    chosen = sample_per_band([item(1, 0.5)])
    assert all(total == 0 for total, _ in chosen.values())


def test_snippet_drops_the_title_and_handles_empty_body():
    row = {"title": "Crash on save", "body": "Steps: open file and save"}
    assert snippet(row) == "Steps: open file and save"
    assert snippet({"title": "Crash on save", "body": ""}) == "(no body)"
