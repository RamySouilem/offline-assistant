"""The libraries that can answer: the iFixit index and, if there is one, a Wikipedia file."""

import argparse
import sys
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Protocol

from assistant import followup, ollama
from assistant.ask import Assistant, Source
from assistant.embed import Embedder
from assistant.encyclopedia import Encyclopedia
from assistant.intros import open_intros
from assistant.route import Router
from assistant.search import KIWIX, LIBRARY, open_library


class Library(Protocol):
    name: str
    book: str  # its name in Kiwix
    size: str

    def read_ahead(self) -> None: ...
    def rephrase(self, question: str) -> str: ...
    def find(self, question: str, query: str) -> list[Source]: ...
    def answer(self, question: str, query: str, sources: Sequence[Source]) -> Iterator[str]: ...


class Libraries:
    def __init__(
        self, repairs: Library, general: Library | None = None, embedder=None, url=ollama.URL
    ):
        self._repairs, self._general = repairs, general
        self._embedder, self._url = embedder, url
        self._router = Router(embedder) if general else None

    def warm_up(self, is_busy: Callable[[], bool], answered: str | None = None) -> None:
        """Load the language model, and let it read what comes before the next question.

        After `answered`, that is probably a follow-up in the same language. What Ollama
        still has in memory takes no time. Stops early when it's busy, because a question
        is more urgent.
        """
        ollama.load(self._url)
        steps = [library.read_ahead for library in (self._general, self._repairs) if library]
        if answered is not None:
            steps.insert(0, lambda: followup.read_ahead(answered, self._url))
        for step in steps:
            if is_busy():
                return
            step()

    def complete(self, question: str, before: str, answer: str) -> str:
        """A follow-up question, written out in full."""
        return followup.complete(question, before, answer, self._url)

    def for_question(self, question: str) -> list[Library]:
        """The library to ask, and the one to try if that doesn't find anything."""
        if self._general is None:
            return [self._repairs]
        if self._router.is_repair(self._embedder.query(question)):
            return [self._repairs, self._general]
        return [self._general, self._repairs]


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data", type=Path, required=True, help="folder with the index and model")
    parser.add_argument("--library", default=LIBRARY, help="name of the iFixit index")
    parser.add_argument("--wikipedia", type=Path, help="Wikipedia ZIM file, for other questions")
    parser.add_argument("--kiwix", default=KIWIX, help="address used in the links")
    parser.add_argument("--ollama", default=ollama.URL)
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")


def open_libraries(args: argparse.Namespace) -> Libraries:
    table = open_library(args.data, args.library)
    if args.wikipedia and not args.wikipedia.is_file():
        sys.exit(f"No such file: {args.wikipedia}")
    embedder = Embedder(args.data / "models", args.threads)
    general = None
    if args.wikipedia:
        general = Encyclopedia(args.wikipedia, embedder, args.ollama, open_intros(args.data))
    return Libraries(Assistant(table, embedder, args.ollama), general, embedder, args.ollama)
