import sys

import numpy as np
import pytest
from test_index import FakeEmbedder

from assistant import index, search
from assistant.embed import DIMENSIONS
from assistant.search import Passage


@pytest.fixture
def table(archive, tmp_path):
    index.build(archive, index.open_table(tmp_path, "test"), FakeEmbedder())
    return search.open_library(tmp_path, "test")


def test_keywords_match_the_title_and_the_text(table):
    assert search.keyword_search(table, "is the Acme any good?", 5)[0].path == "Device/Laptop"
    assert search.keyword_search(table, "zebra", 5) == []


def test_vector_search_returns_the_closest_passage_first(table):
    vector = np.zeros(DIMENSIONS, np.float32)
    vector[0] = 1
    row = table.search().limit(1).to_list()[0]
    table.add([{**row, "path": "Guide/Closest", "vector": vector * 5}])
    assert search.vector_search(table, vector, 1)[0].path == "Guide/Closest"


def test_a_passage_found_by_both_searches_comes_first():
    a, b, c = (Passage(name, name, "Steps", "", 0) for name in "abc")
    assert search.merge([[a, b], [c, b]], limit=2)[0] == b


def test_each_page_appears_once_with_its_best_passage():
    intro, steps, other = (
        Passage("a", "", "Introduction", "", 0),
        Passage("a", "", "Steps", "", 1),
        Passage("b", "", "", "", 0),
    )
    assert search.merge([[steps, intro, other]], limit=5) == [steps, other]


def test_the_original_question_is_searched_only_when_it_was_rewritten(table):
    class Vectors:
        def query(self, text):
            return np.ones(DIMENSIONS, np.float32)

    same = search.all_searches(table, Vectors(), "Acme", "Acme")
    assert list(same) == ["keywords", "vectors"]
    rewritten = search.all_searches(table, Vectors(), "Mon Acme", "Acme")
    assert list(rewritten) == ["keywords", "vectors", "question"]


def test_link_keeps_the_special_characters_of_the_path():
    passage = Passage("Guide/HP+Envy+Fan/1", "", "", "", 0)
    assert passage.url("http://debian:8090", "ifixit") == (
        "http://debian:8090/content/ifixit/Guide/HP%2BEnvy%2BFan/1"
    )


def test_a_missing_index_is_reported_and_not_created(tmp_path):
    with pytest.raises(SystemExit, match="No index"):
        search.open_library(tmp_path, "test")
    assert list(tmp_path.iterdir()) == []


def test_an_index_without_keywords_is_reported(tmp_path):
    index.open_table(tmp_path, "test")
    with pytest.raises(SystemExit, match="keyword index is missing"):
        search.open_library(tmp_path, "test")


def test_still_searches_when_ollama_is_down(table, tmp_path, monkeypatch, capsys):
    class QueryEmbedder:
        def __init__(self, model_dir, threads):
            pass

        def query(self, text):
            return np.ones(DIMENSIONS, np.float32)

    def no_ollama(question, ollama):
        raise ConnectionRefusedError("connection refused")

    monkeypatch.setattr(search, "Embedder", QueryEmbedder)
    monkeypatch.setattr(search, "rewrite", no_ollama)
    arguments = ["search", "Acme laptop", "--data", str(tmp_path), "--library", "test"]
    monkeypatch.setattr(sys, "argv", arguments)
    search.main()
    output, warning = capsys.readouterr()
    assert "without the language model: connection refused" in warning
    assert "http://debian:8090/content/test/Device/Laptop" in output
    assert "keywords #1" in output
