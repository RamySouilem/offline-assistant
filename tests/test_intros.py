import sys

import numpy as np
import pytest
from conftest import Page
from libzim.reader import Archive
from libzim.writer import Creator
from test_encyclopedia import WordEmbedder, article

from assistant import intros
from assistant.encyclopedia import Encyclopedia

FILLER = "This sentence only makes the page long enough to be an article. " * 20


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "wikipedia_mini.zim"
    with Creator(path) as creator:
        for title in ("Bread", "Paris", "Eiffel_Tower", "Oven"):
            creator.add_item(article(title, f"{title} is something.", FILLER))
        creator.add_item(article("Category:Food", FILLER))
        creator.add_item(Page("Section", "<h1>Short</h1>"))
        creator.add_redirection("Loaf", "Loaf", "Bread", {})
    return path


@pytest.fixture
def run(file, tmp_path, monkeypatch):
    """Runs the command with a data folder, which it returns."""
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(intros, "Embedder", lambda *_: WordEmbedder())
    monkeypatch.setattr(intros, "SAVE_EVERY", 2)
    monkeypatch.setattr(intros, "VECTOR_INDEX_ROWS", 4)

    def run(zim=file):
        monkeypatch.setattr(sys, "argv", ["intros", str(zim), "--data", str(data)])
        intros.main()
        return data

    return run


def test_reads_only_the_start_of_articles(file):
    found = list(intros.read_intros(Archive(file)))
    assert {intro.path for intro in found} == {"Bread", "Paris", "Eiffel_Tower", "Oven"}
    assert all(len(intro.text) <= intros.CHARACTERS for intro in found)
    assert "Paris. Paris is something." in [intro.text for intro in found]


def test_carries_on_where_it_stopped(run, monkeypatch):
    save = intros._save
    saved = []

    def stop_after_one(table, embedder, batch):
        if saved:
            raise KeyboardInterrupt
        saved.extend(batch)
        save(table, embedder, batch)

    monkeypatch.setattr(intros, "_save", stop_after_one)
    with pytest.raises(SystemExit, match="Stopped"):
        run()
    monkeypatch.setattr(intros, "_save", save)
    table = intros.open_intros(run())
    paths = table.to_arrow()["path"].to_pylist()
    assert sorted(paths) == ["Bread", "Eiffel_Tower", "Oven", "Paris"]


def test_an_unfinished_index_is_not_used(run, tmp_path, monkeypatch):
    assert intros.open_intros(tmp_path) is None
    monkeypatch.setattr(intros, "VECTOR_INDEX_ROWS", 100)
    assert intros.open_intros(run()) is None


def test_does_not_mix_two_files(run, file, tmp_path):
    run()
    other = tmp_path / "other.zim"
    other.write_bytes(file.read_bytes())
    with pytest.raises(SystemExit, match="started with wikipedia_mini.zim"):
        run(other)


def test_proposes_similar_articles_that_the_file_has(run, file):
    table = intros.open_intros(run())
    library = Encyclopedia(file, WordEmbedder(), intros=table)
    vector = WordEmbedder().query("Oven").astype(np.float32)
    assert library._similar(vector)[0] == "Oven"
