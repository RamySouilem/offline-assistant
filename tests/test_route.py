import numpy as np
import pytest

from assistant.libraries import Libraries
from assistant.route import GENERAL, REPAIR, Router


class TwoKinds:
    """Stands in for the search model: repairs point one way, everything else another."""

    def query(self, text):
        repair = text in REPAIR or "broken" in text
        return np.array([1.0, 0.2] if repair else [0.2, 1.0])


def test_chooses_by_the_closest_examples():
    router = Router(TwoKinds())
    assert router.is_repair(np.array([1.0, 0.3]))
    assert not router.is_repair(np.array([0.3, 1.0]))
    assert not set(REPAIR) & set(GENERAL)


@pytest.mark.parametrize(
    ("question", "order"),
    [("broken lamp", ["repairs", "general"]), ("who was Molière", ["general", "repairs"])],
)
def test_the_other_library_comes_second(question, order):
    assert Libraries("repairs", "general", TwoKinds()).for_question(question) == order


def test_without_wikipedia_there_is_only_one_library():
    assert Libraries("repairs").for_question("who was Molière") == ["repairs"]
