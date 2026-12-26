import json
import sys

import numpy as np
import pytest
from test_index import FakeEmbedder

from assistant import evaluate, index
from assistant.embed import DIMENSIONS
from assistant.search import Passage


class QueryEmbedder:
    def __init__(self, model_dir, threads):
        pass

    def query(self, text):
        return np.ones(DIMENSIONS, np.float32)


def write(file, *rows):
    file.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    return file


def question(text, paths, language="en", split="tune"):
    return {"question": text, "language": language, "split": split, "paths": paths}


def test_place_counts_from_one_and_accepts_any_right_page():
    results = [Passage(path, "", "", "", 0) for path in "abc"]
    assert evaluate.place(results, {"c", "b"}) == 2
    assert evaluate.place(results, {"z"}) is None


def test_summary_counts_a_missed_question_as_zero():
    assert evaluate.summary([1, 2, 9, None]) == "top 5: 2/4  first: 1/4  MRR: 0.40"


def test_reads_only_the_chosen_split(tmp_path):
    file = write(tmp_path / "q", question("a", []), question("b", ["x"], split="test"))
    assert [q.text for q in evaluate.read_questions(file, "test")] == ["b"]


def run(monkeypatch, tmp_path, file):
    monkeypatch.setattr(evaluate, "Embedder", QueryEmbedder)
    monkeypatch.setattr(evaluate, "rewrite", lambda question, ollama: question)
    arguments = ["evaluate", str(file), "--data", str(tmp_path), "--library", "test"]
    monkeypatch.setattr(sys, "argv", arguments)
    evaluate.main()


def test_reports_each_method_and_the_misses(archive, tmp_path, monkeypatch, capsys):
    index.build(archive, index.open_table(tmp_path, "test"), FakeEmbedder())
    file = write(
        tmp_path / "q",
        question("Acme laptop", ["Device/Laptop"]),
        question("zebra", ["Guide/Missing"], language="fr"),
        question("not in the library", []),
    )
    run(monkeypatch, tmp_path, file)
    output = capsys.readouterr().out
    assert "Missed (keywords -, vectors -, question -, merged -): zebra" in output
    assert "keywords  top 5: 1/2" in output
    assert "\nfr\n" in output


def test_stops_when_the_split_has_no_questions(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        run(monkeypatch, tmp_path, write(tmp_path / "q", question("a", [])))
