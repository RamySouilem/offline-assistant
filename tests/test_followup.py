import pytest

from assistant import followup, ollama

BEFORE = "who painted the ceiling of the sistine chapel"
ANSWER = "Michelangelo painted it [1][2]."


@pytest.fixture
def model(monkeypatch):
    """Answers with `model.says`, and keeps what it was asked."""

    class Model:
        says = ""
        asked = None

        def chat(self, system, user, max_tokens, url, turns):
            self.asked, self.turns = user, turns
            yield self.says

    model = Model()
    monkeypatch.setattr(ollama, "chat", model.chat)
    return model


def test_fills_in_what_the_question_points_to(model):
    model.says = "when was Michelangelo born\nHe was"
    full = followup.complete("when was he born", BEFORE, ANSWER)
    assert full == "when was Michelangelo born"
    assert "Answer: Michelangelo painted it.\nNext: when was he born" in model.asked


def test_shows_examples_in_the_language_of_the_question(model):
    followup.complete("متى توفي؟", BEFORE, ANSWER)
    assert all("ا" in text for _, text in model.turns)


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "Michelangelo.",
        "when was he born? Michelangelo was born in 1475 in Caprese, near Arezzo, "
        "and he died in Rome in 1564, a few weeks before his birthday.",
    ],
)
def test_refuses_an_answer_instead_of_a_question(model, answer):
    model.says = answer
    assert followup.complete("when was he born", BEFORE, ANSWER) == f"when was he born ({BEFORE})"


def test_a_new_subject_stays_as_it_is(model):
    model.says = "why is the sky blue"
    assert followup.complete("why is the sky blue", BEFORE, ANSWER) == "why is the sky blue"


def test_clear_questions_skip_the_model(model):
    question = "how tall is the Eiffel tower exactly"
    assert followup.complete(question, BEFORE, ANSWER) == question
    assert model.asked is None


@pytest.mark.parametrize("question", ["and in Europe?", "is it older than the Eiffel tower"])
def test_unclear_questions_need_the_model(question):
    assert not followup.is_complete(question)
