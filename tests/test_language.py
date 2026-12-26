import json
from pathlib import Path

import pytest

from assistant.language import detect

QUESTIONS = Path(__file__).parents[1] / "questions" / "ifixit.jsonl"
NAMES = {"en": None, "fr": "French", "ar": "Arabic"}


def test_recognises_the_language_of_every_evaluation_question():
    for line in QUESTIONS.read_text(encoding="utf-8").splitlines():
        question = json.loads(line)
        assert detect(question["question"]) == NAMES[question["language"]], question["question"]


@pytest.mark.parametrize(
    ("question", "language"),
    [
        ("batterie Nokia 6", "French"),
        ("l’afficheur d'un Kobo", "French"),
        ("بطارية Nokia 6", "Arabic"),
        ("Galaxy J7", None),
        ("LG D855 won't charge", None),
        ("Le Creuset lid is loose, how do I replace the knob?", None),
        ("Mi pantalla está rota", None),
    ],
)
def test_short_and_mixed_questions(question, language):
    assert detect(question) == language
