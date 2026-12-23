import numpy as np
import pytest

from assistant import index
from assistant.embed import DIMENSIONS


class FakeEmbedder:
    """Stands in for the 135 MB model. Can fail on purpose, like a power cut."""

    def __init__(self, fail_after=None):
        self.texts, self.fail_after = [], fail_after

    def passages(self, texts):
        if self.fail_after is not None and len(self.texts) >= self.fail_after:
            raise KeyboardInterrupt
        self.texts += texts
        return np.ones((len(texts), DIMENSIONS), np.float32)


def rows(table):
    columns = table.to_arrow().select(["path", "heading", "number"]).to_pylist()
    return sorted((r["path"], r["heading"], r["number"]) for r in columns)


EVERYTHING = [
    ("Device/Laptop", "Summary", 0),
    ("Guide/Fan/1", "Introduction", 0),
    ("Guide/Fan/1", "Steps", 1),
]


def test_indexes_every_page_with_text(archive, tmp_path):
    table, embedder = index.open_table(tmp_path, "test"), FakeEmbedder()
    index.build(archive, table, embedder)
    assert rows(table) == EVERYTHING
    assert "Acme Laptop. Summary. A laptop." in embedder.texts


def test_carries_on_after_an_interruption(archive, tmp_path, monkeypatch):
    monkeypatch.setattr(index, "SAVE_EVERY", 1)
    with pytest.raises(KeyboardInterrupt):
        index.build(archive, index.open_table(tmp_path, "test"), FakeEmbedder(fail_after=1))
    saved = rows(index.open_table(tmp_path, "test"))
    assert 0 < len(saved) < len(EVERYTHING)

    second = FakeEmbedder()
    index.build(archive, index.open_table(tmp_path, "test"), second)
    assert rows(index.open_table(tmp_path, "test")) == EVERYTHING
    assert len(second.texts) == len(EVERYTHING) - len(saved)


def test_running_again_when_finished_adds_nothing(archive, tmp_path):
    for _ in range(2):
        index.build(archive, index.open_table(tmp_path, "test"), FakeEmbedder())
    assert rows(index.open_table(tmp_path, "test")) == EVERYTHING


def test_member_profiles_are_not_read(archive):
    paths = [page.path for page in index.read_pages(archive)]
    assert sorted(paths) == ["Device/Empty", "Device/Laptop", "Guide/Fan/1"]


def test_progress_counts_the_pages_of_earlier_runs(archive, capsys, monkeypatch):
    monkeypatch.setattr(index, "LOG_SECONDS", 0)
    last_entry = archive.all_entry_count
    progress = index._Progress(4, index._pages_before(archive, last_entry))
    progress.pages_read = 1
    progress.log("Guide/Fan/1")
    assert capsys.readouterr().out.startswith("4 of about 4 pages")
