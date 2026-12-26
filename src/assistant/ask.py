"""Answer a question from the library, with links to the pages used.

python -m assistant.ask "how do I replace the battery of an LG G5" --data /mnt/data/rag
"""

import argparse
import re
import sys
import time
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import lancedb

from assistant import ollama
from assistant.device import same_device
from assistant.embed import Embedder
from assistant.language import detect
from assistant.rewrite import rewrite
from assistant.search import COLUMNS, KIWIX, LIBRARY, Passage, all_searches, merge, open_library

# The model reads about 45 tokens a second on the server: this is up to 20 seconds.
SOURCES = 3
FIRST_PAGE_PASSAGES = 3
MAX_TOKENS = 250
# When even the closest passage is farther away than this, the question isn't about the
# library and the model isn't asked. On the "tune" questions, all those with an answer
# were under 0.13 and three of the five without one were over 0.16. The model has to
# recognise the ones in between.
MAX_DISTANCE = 0.155

# Longer questions would push the instructions out of the model's context.
MAX_QUESTION = 500

NOT_FOUND = "I couldn't find anything about this in the library."

PROMPT = """\
You answer questions using only the numbered sources from a repair library.

- Write 2 to 4 short sentences of plain text, in {language}.
- Put the number of the source after each fact, like [1].
- Use only what the sources say. Keep part names, tools and model numbers in English.
- For a repair, don't retell the steps. Say which guide fits, the tools, the difficulty, \
the time and any warning. The reader will follow the guide itself, which has pictures.
{device}
- If the sources don't answer the question, say only that the library doesn't answer it."""

OTHER_DEVICE = (
    "- If the sources are about another device than the one in the question, say so first."
)
SAME_DEVICE = "- Source [1] is about the device in the question."


@dataclass(frozen=True)
class Source:
    """A page, with the passages of it that the model gets to read."""

    page: Passage
    texts: list[str]


def clean(question: str) -> str:
    """Accept questions as people paste them: any spacing, digits or length."""
    text = unicodedata.normalize("NFKC", question)
    # Model numbers in the library use the digits 0 to 9, Arabic keyboards may not.
    text = "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)
    # Control characters are dropped, and also the marks that only set the text direction.
    text = "".join(c if c.isspace() or c.isprintable() else "" for c in text)
    text = " ".join(text.split())
    if len(text) > MAX_QUESTION:
        text = text[: MAX_QUESTION + 1].rsplit(" ", 1)[0][:MAX_QUESTION]
    return text


def has_match(rankings: Mapping[str, Sequence[Passage]]) -> bool:
    closest = [passages[0].distance for passages in rankings.values() if passages]
    return any(distance is not None and distance <= MAX_DISTANCE for distance in closest)


def gather(table: lancedb.table.Table, pages: Sequence[Passage]) -> list[Source]:
    """The best passage of each page. The first page also gets its opening passages.

    A question usually matches a guide's introduction, but the answer is in its steps.
    """
    sources = [Source(page, [page.text]) for page in pages[:SOURCES]]
    if sources:
        first = sources[0].page
        opening = [p for p in _opening(table, first.path) if p != first]
        chosen = sorted([first, *opening[: FIRST_PAGE_PASSAGES - 1]], key=lambda p: p.number)
        sources[0] = Source(first, [p.text for p in chosen])
    return sources


def _opening(table: lancedb.table.Table, path: str) -> list[Passage]:
    quoted = path.replace("'", "''")
    where = f"path = '{quoted}' AND number < {FIRST_PAGE_PASSAGES}"
    rows = table.search().where(where).select(COLUMNS).limit(FIRST_PAGE_PASSAGES).to_list()
    return sorted((Passage(**row) for row in rows), key=lambda passage: passage.number)


def user_message(question: str, sources: Sequence[Source]) -> str:
    blocks = [
        f"[{number}] {source.page.title}\n" + "\n".join(source.texts)
        for number, source in enumerate(sources, 1)
    ]
    return "\n\n".join([*blocks, f"Question: {question}"])


def instructions(question: str, device: str = OTHER_DEVICE) -> str:
    """The instructions, naming the language of the question.

    Told only to use "the language of the question", the model answered about half of the
    very short French and Arabic questions in English. Naming the language after the
    question fixed that too, but the model then missed guides that were in the sources.
    """
    language = detect(question) or "the language of the question"
    return PROMPT.format(language=language, device=device)


def messages(question: str, query: str, sources: Sequence[Source]) -> tuple[str, str]:
    """The instructions, and the sources with the question.

    When the first page is about the right device, the model reads only that one. Pages
    about other devices made it say that there is no guide, and take longer to answer.
    """
    if same_device(sources[0].page.title, query):
        return instructions(question, SAME_DEVICE), user_message(question, sources[:1])
    return instructions(question), user_message(question, sources)


def cited(answer: str) -> set[int]:
    """Source numbers in the answer: [1], [2, 3] or [1][2], also with Arabic digits."""
    groups = re.findall(r"\[([\d,،\s]+)\]", answer)
    return {int(number) for group in groups for number in re.findall(r"\d+", group)}


class Assistant:
    """Answers questions. Keeps the search model in memory between them."""

    def __init__(self, table: lancedb.table.Table, embedder: Embedder, url: str = ollama.URL):
        self._table, self._embedder, self._url = table, embedder, url
        self.passages = table.count_rows()

    def rephrase(self, question: str) -> str:
        """The question as a short English search query."""
        return rewrite(question, self._url)

    def find(self, question: str, query: str) -> list[Source]:
        """The pages to answer from. Empty when nothing is close to the question."""
        rankings = all_searches(self._table, self._embedder, question, query)
        if not has_match(rankings):
            return []
        return gather(self._table, merge(list(rankings.values()), SOURCES))

    def answer(self, question: str, query: str, sources: Sequence[Source]) -> Iterator[str]:
        return ollama.chat(*messages(question, query, sources), MAX_TOKENS, self._url)


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question from a library.")
    parser.add_argument("question")
    parser.add_argument("--data", type=Path, required=True, help="folder with the index and model")
    parser.add_argument("--library", default=LIBRARY)
    parser.add_argument("--kiwix", default=KIWIX, help="address used in the links")
    parser.add_argument("--ollama", default=ollama.URL)
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()

    table = open_library(args.data, args.library)
    embedder = Embedder(args.data / "models", args.threads)
    assistant = Assistant(table, embedder, args.ollama)
    question = clean(args.question)
    start = time.perf_counter()
    try:
        query = assistant.rephrase(question)
        sources = assistant.find(question, query)
        if not sources:
            print(NOT_FOUND)
            return
        answer, first_word = "", 0.0
        for part in assistant.answer(question, query, sources):
            first_word = first_word or time.perf_counter() - start
            answer += part
            print(part, end="", flush=True)
    except OSError as error:
        sys.exit(f"The language model isn't available: {error}")

    print("\n\nSources (* = used in the answer):")
    used = cited(answer)
    for number, source in enumerate(sources, 1):
        print(f"{'*' if number in used else ' '} [{number}] {source.page.title}")
        print(f"      {source.page.url(args.kiwix, args.library)}")
    print(f"\nFirst word after {first_word:.0f} s, done after {time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()
