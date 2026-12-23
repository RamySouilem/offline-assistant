import pytest

from assistant.chunk import Section, chunk_page


def sentences(count, words=10):
    return " ".join(f"s{n} " + "word " * (words - 2) + "end." for n in range(count))


def test_short_section_is_one_chunk():
    chunks = chunk_page("Fan", [Section("Step 1", "Unplug it.  Open\nthe cover.")])
    assert [(c.title, c.heading, c.text, c.number) for c in chunks] == [
        ("Fan", "Step 1", "Unplug it. Open the cover.", 0)
    ]


def test_long_section_respects_the_limit_and_keeps_every_sentence():
    chunks = chunk_page("Fan", [Section("Steps", sentences(20))], max_words=45, overlap_words=10)
    assert all(len(c.text.split()) <= 45 for c in chunks)
    text = " ".join(c.text for c in chunks)
    assert all(f"s{n} " in text for n in range(20))
    assert [c.number for c in chunks] == list(range(len(chunks)))


def test_next_chunk_repeats_the_last_sentence():
    first, second = chunk_page(
        "Fan", [Section("Steps", sentences(6))], max_words=40, overlap_words=10
    )
    assert first.text.split()[-10] == "s3"
    assert second.text.startswith("s3 ")


def test_headings_are_never_mixed():
    chunks = chunk_page("Fan", [Section("Tools", "A spudger."), Section("Step 1", "Open it.")])
    assert [(c.heading, c.text) for c in chunks] == [
        ("Tools", "A spudger."),
        ("Step 1", "Open it."),
    ]


def test_text_without_punctuation_is_still_split():
    chunks = chunk_page("Specs", [Section("Table", "cell " * 100)], max_words=30, overlap_words=5)
    assert all(len(c.text.split()) <= 30 for c in chunks)
    assert sum(len(c.text.split()) for c in chunks) == 100


def test_empty_section_gives_nothing():
    assert chunk_page("Fan", [Section("Empty", "  \n ")]) == []


def test_overlap_must_be_smaller_than_the_chunk():
    with pytest.raises(ValueError):
        chunk_page("Fan", [], max_words=10, overlap_words=10)
