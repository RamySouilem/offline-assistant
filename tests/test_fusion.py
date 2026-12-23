import pytest

from assistant.fusion import reciprocal_rank_fusion


def order(*rankings):
    return [item for item, _ in reciprocal_rank_fusion(rankings)]


def test_a_result_in_both_lists_beats_the_top_of_one():
    assert order(["a", "b"], ["c", "b"])[0] == "b"


def test_one_empty_search_keeps_the_other_ranking():
    assert order([], ["a", "b", "c"]) == ["a", "b", "c"]


def test_scores():
    assert dict(reciprocal_rank_fusion([["a"], ["b", "a"]])) == pytest.approx(
        {"a": 1 / 61 + 1 / 62, "b": 1 / 61}
    )


def test_repeats_in_one_list_count_once():
    assert dict(reciprocal_rank_fusion([["a", "a", "b"]])) == pytest.approx(
        {"a": 1 / 61, "b": 1 / 62}
    )
