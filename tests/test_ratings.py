import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from assistant import ratings
from assistant.evaluate import read_questions
from assistant.search import LIBRARY, Passage

ONE, TWO = "1" * 32, "2" * 32
FAN = Passage("Guide/A+B's fan/1", "Fan", "", "", 0)


def answer(rating, question="my fan is loud", cited=(1,), pages=(FAN,)):
    return {
        "rating": rating,
        "question": question,
        "query": "loud fan",
        "answer": "Replace it [1].",
        "sources": [
            {"title": page.title, "url": page.url("http://debian:8090", LIBRARY)} for page in pages
        ],
        "cited": list(cited),
    }


@pytest.fixture
def file(tmp_path):
    return tmp_path / "ratings.jsonl"


@pytest.fixture
def rate(file):
    app = FastAPI()
    app.include_router(ratings.router(file))
    client = TestClient(app)
    return lambda answer_id, body: client.put(f"/api/ratings/{answer_id}", json=body).status_code


def test_a_good_rating_becomes_a_test_question(rate, file, tmp_path, capsys):
    assert rate(ONE, answer("good", "ventilateur trop bruyant")) == 204
    ratings.main([str(file)])
    line = capsys.readouterr().out
    questions = tmp_path / "questions.jsonl"
    questions.write_text(line, encoding="utf-8")
    [question] = read_questions(questions, json.loads(line)["split"])
    assert question.text == "ventilateur trop bruyant"
    assert question.language == "fr"
    assert question.paths == {FAN.path}


def test_a_good_rating_for_finding_nothing_expects_no_page(rate, file):
    rate(ONE, answer("good", "boil an egg", cited=(), pages=()))
    [row] = ratings.read_ratings(file)
    assert ratings.as_question(row, LIBRARY)["paths"] == []


@pytest.mark.parametrize(
    ("body", "library"),
    [
        (answer("bad"), LIBRARY),
        (answer("good", cited=()), LIBRARY),
        (answer("good", cited=(7,)), LIBRARY),
        (answer("good"), "wikipedia"),
    ],
)
def test_lists_the_answers_whose_right_page_is_unknown(rate, file, capsys, body, library):
    rate(ONE, body)
    ratings.main([str(file), "--library", library])
    printed = capsys.readouterr()
    assert printed.out == ""
    assert "my fan is loud" in printed.err
    assert "Replace it [1]." in printed.err


def test_the_last_rating_counts_and_can_be_taken_back(rate, file):
    rate(ONE, answer("good", "one"))
    rate(TWO, answer("good", "two"))
    rate(ONE, answer("bad", "one"))
    rate(TWO, answer(None, "two"))
    assert [(row["question"], row["rating"]) for row in ratings.read_ratings(file)] == [
        ("one", "bad")
    ]


def test_a_damaged_line_does_not_lose_the_others(rate, file, capsys):
    rate(ONE, answer("good"))
    with file.open("a", encoding="utf-8") as lines:
        lines.write('{"id": "3\n')
    rate(TWO, answer("good", "two"))
    assert len(ratings.read_ratings(file)) == 2
    assert "line 2" in capsys.readouterr().err


def test_refuses_what_the_page_never_sends(rate, file):
    assert rate("../etc", answer("good")) in (404, 422)
    assert rate("short", answer("good")) == 422
    assert rate(ONE, answer("great")) == 422
    assert not file.exists()
