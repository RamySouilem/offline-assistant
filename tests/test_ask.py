import sys

import numpy as np
import pytest
from test_index import FakeEmbedder

from assistant import ask, index, libraries, search
from assistant.chunk import MAX_WORDS
from assistant.embed import DIMENSIONS
from assistant.search import Passage


@pytest.fixture
def table(archive, tmp_path):
    index.build(archive, index.open_table(tmp_path, "test"), FakeEmbedder())
    return search.open_library(tmp_path, "test")


def passage(path="a", number=0, text="", distance=None):
    return Passage(path, f"Title {path}", "Steps", text, number, distance)


def test_far_passages_are_no_match():
    far, near = passage(distance=0.2), passage(distance=0.1)
    assert not ask.has_match({"keywords": [passage()], "vectors": [far], "question": []})
    assert ask.has_match({"vectors": [far], "question": [near]})


def test_the_first_page_brings_its_opening_passages(table):
    rows = table.search().select(search.COLUMNS).limit(10).to_list()
    steps = next(Passage(**row) for row in rows if row["heading"] == "Steps")
    sources = ask.gather(table, [steps, passage("b", text="other page")])
    assert [len(source.texts) for source in sources] == [2, 1]
    assert sources[0].texts[1] == steps.text


def test_a_late_passage_of_the_first_page_is_kept(table):
    row = table.search().where("path = 'Guide/Fan/1'").limit(1).to_list()[0]
    extra = [{**row, "path": "it's", "number": n, "text": f"part {n}"} for n in range(9)]
    table.add([{k: v for k, v in r.items() if not k.startswith("_")} for r in extra])
    [source] = ask.gather(table, [passage("it's", 7, "part 7")])
    assert source.texts == ["part 0", "part 1", "part 7"]


def test_the_message_numbers_the_sources_and_ends_with_the_question():
    sources = [ask.Source(passage("a"), ["one", "two"]), ask.Source(passage("b"), ["three"])]
    assert ask.user_message("Why?", sources) == (
        "[1] Title a\none\ntwo\n\n[2] Title b\nthree\n\nQuestion: Why?"
    )


def test_the_instructions_name_the_language_of_the_question():
    assert "plain text, in French." in ask.instructions("batterie Nokia 6")
    assert "in the language of the question." in ask.instructions("LG G5")


def test_the_model_reads_only_the_page_about_the_right_device():
    sources = [
        ask.Source(Passage("a", "LG G5 Battery Replacement", "Steps", "right", 0), ["right"]),
        ask.Source(Passage("b", "LG G6 Battery Replacement", "Steps", "wrong", 0), ["wrong"]),
    ]
    system, user = ask.messages("batterie LG G5", "LG G5 battery replacement", sources)
    assert ask.SAME_DEVICE in system and ask.OTHER_DEVICE not in system
    assert "right" in user and "wrong" not in user
    # No guide for this one: the model sees everything and has to say so.
    system, user = ask.messages("batterie LG G4", "LG G4 battery replacement", sources)
    assert ask.OTHER_DEVICE in system and ask.SAME_DEVICE not in system
    assert "right" in user and "wrong" in user


def test_the_longest_message_fits_the_context_of_the_model():
    # Ollama drops the start of longer prompts without a warning. 4096 tokens are set
    # on the server, and Arabic questions and English text take up to 3 per word.
    passages = ask.FIRST_PAGE_PASSAGES + ask.SOURCES - 1
    words = passages * MAX_WORDS + len(ask.PROMPT.split())
    assert 3 * words + ask.MAX_TOKENS < 4096


def test_finds_the_cited_numbers():
    assert ask.cited("Use a T6 [1][3], or [2, 4]. Part [A12] fits.") == {1, 2, 3, 4}
    assert ask.cited("استخدم مفك T6 [١] [٢، ٣].") == {1, 2, 3}


@pytest.mark.parametrize(
    ("typed", "cleaned"),
    [
        (" my  fan\r\nis loud\t", "my fan is loud"),
        ("بطارية S٢٣", "بطارية S23"),
        ("\u202bLG\u00a0G5\u202c", "LG G5"),
        ("ｉＰｈｏｎｅ １３", "iPhone 13"),
        ("x" * 600, "x" * 500),
        ("a" * 499 + " bcd", "a" * 499),
    ],
)
def test_cleans_questions(typed, cleaned):
    assert ask.clean(typed) == cleaned


@pytest.fixture
def run(table, tmp_path, monkeypatch, capsys):
    def run(distance_vector, answer):
        class QueryEmbedder:
            def __init__(self, model_dir, threads):
                pass

            def query(self, text):
                return distance_vector

        monkeypatch.setattr(libraries, "Embedder", QueryEmbedder)
        monkeypatch.setattr(ask.rewrite, "rewrite", lambda question, url: question)
        monkeypatch.setattr(ask.ollama, "chat", answer)
        arguments = ["ask", "Acme laptop", "--data", str(tmp_path), "--library", "test"]
        monkeypatch.setattr(sys, "argv", arguments)
        ask.main()
        return capsys.readouterr().out

    return run


def test_prints_the_answer_with_its_sources(run):
    close = np.full(DIMENSIONS, 1 / DIMENSIONS, np.float32)  # dot product 1 with every passage
    output = run(close, lambda *_: iter(["It is ", "a laptop [1]."]))
    assert "It is a laptop [1]." in output
    assert "* [1]" in output and "  [2]" in output
    assert "http://debian:8090/content/test/" in output


def test_does_not_ask_the_model_without_a_match(run):
    def fail(*_):
        raise AssertionError("asked the model")

    assert ask.NOT_FOUND in run(np.zeros(DIMENSIONS, np.float32), fail)


def test_reports_that_ollama_is_down(run):
    def down(*_):
        raise ConnectionRefusedError("connection refused")

    close = np.full(DIMENSIONS, 1 / DIMENSIONS, np.float32)
    with pytest.raises(SystemExit, match="isn't available"):
        run(close, down)
