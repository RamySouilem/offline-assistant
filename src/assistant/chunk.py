"""Split a page into passages small enough to search and to send to the model.

The model reads about 45 tokens a second on the server, so every extra passage
adds seconds to the wait. Sizes are in words: 170 words is roughly 230 tokens.
"""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

MAX_WORDS = 170
OVERLAP_WORDS = 25

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Section:
    """A heading and the text under it."""

    heading: str
    text: str


@dataclass(frozen=True)
class Chunk:
    """One passage. `number` is its position on the page, from 0."""

    title: str
    heading: str
    text: str
    number: int


def chunk_page(
    title: str,
    sections: Iterable[Section],
    max_words: int = MAX_WORDS,
    overlap_words: int = OVERLAP_WORDS,
) -> list[Chunk]:
    """Split each section on its own, so a passage never mixes two headings."""
    if not 0 <= overlap_words < max_words:
        raise ValueError("overlap_words must be at least 0 and less than max_words")
    chunks: list[Chunk] = []
    for section in sections:
        for text in _split(section.text, max_words, overlap_words):
            chunks.append(Chunk(title, section.heading, text, len(chunks)))
    return chunks


def _split(text: str, max_words: int, overlap_words: int) -> Iterator[str]:
    """Pack whole sentences into passages of at most max_words.

    Each passage starts with the last sentences of the one before, as long as
    they fit in overlap_words, so an instruction isn't cut from its context.
    """
    current: list[list[str]] = []  # sentences, each a list of words
    for sentence in _sentences(text, max_words):
        if current and _count(current) + len(sentence) > max_words:
            yield _join(current)
            room = min(overlap_words, max_words - len(sentence))
            current = _tail(current, room)
        current.append(sentence)
    if current:
        yield _join(current)


def _sentences(text: str, max_words: int) -> Iterator[list[str]]:
    for sentence in _SENTENCE_END.split(text):
        words = sentence.split()
        # Tables and lists can be one endless "sentence": cut those by length.
        for start in range(0, len(words), max_words):
            yield words[start : start + max_words]


def _tail(sentences: list[list[str]], max_words: int) -> list[list[str]]:
    tail: list[list[str]] = []
    for sentence in reversed(sentences):
        if _count(tail) + len(sentence) > max_words:
            break
        tail.insert(0, sentence)
    return tail


def _count(sentences: list[list[str]]) -> int:
    return sum(len(sentence) for sentence in sentences)


def _join(sentences: list[list[str]]) -> str:
    return " ".join(word for sentence in sentences for word in sentence)
