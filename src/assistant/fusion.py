"""Merge the results of several searches into one ranking."""

from collections.abc import Hashable, Iterable, Sequence


def reciprocal_rank_fusion[T: Hashable](
    rankings: Iterable[Sequence[T]], k: int = 60
) -> list[tuple[T, float]]:
    """Score each result by its position in every ranking, best first.

    Keyword and vector searches give scores that can't be compared, but
    positions can: a result earns 1 / (k + position) from each ranking it is in.
    k = 60 is the usual value (Cormack et al., 2009). A higher k gives less
    weight to the very top places.
    """
    scores: dict[T, float] = {}
    for ranking in rankings:
        # dict.fromkeys drops repeats, so one list can't count a result twice.
        for position, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + position)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
