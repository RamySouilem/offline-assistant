"""Answer questions from the offline Wikipedia, with the search index inside its Kiwix file.

Nothing has to be prepared: the file already holds an index of every word. That
search ranks whole articles though, and wants every word to match. So it only
proposes articles, together with the articles named in the query. Their passages
are then compared with the question by the search model.
"""

import html
import math
import re
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Sequence
from pathlib import Path
from posixpath import dirname, join, normpath
from urllib.parse import unquote

import lancedb
import numpy as np
from libzim.reader import Archive, Entry
from libzim.search import Query, Searcher

from assistant import ollama
from assistant.ask import MAX_TOKENS, SOURCES, Source, user_message
from assistant.chunk import Chunk, chunk_page
from assistant.embed import Embedder
from assistant.intros import similar
from assistant.language import detect
from assistant.search import Passage
from assistant.wikipedia import parse_article

# Articles read for each search. Each one can cost the server's hard disk a few seeks.
NAMED, FOUND = 4, 6  # twice as many for English questions
SIMILAR = 6  # from the index of introductions, if there is one
# Passages compared by the search model, which reads about 14 a second on the server.
COMPARED = 24
# Smaller batches than for indexing: less padding makes them faster here, and they need
# 300 MB less memory.
BATCH = 4
LONGEST_NAME = 7  # words
REDIRECT_BYTES = 2_000
_REDIRECT = re.compile(r"""http-equiv="refresh".*?<a href="([^"#]+)""", re.S)
MAX_QUERY = 40  # tokens
# Farther away than this, no article is about the question. Most questions without an
# answer do have a related article, so it's mainly up to the model to notice those.
MAX_DISTANCE = 0.17
# Articles this much farther away than the best one only cost reading time.
MARGIN = 0.04
# For the order of the articles, one that the question names counts as this much closer,
# and one as this much closer for each time its page is ten times larger. Without this,
# the hockey player Michelangelo Rampulla came before Michelangelo.
NAME_BONUS = 0.03
SIZE_BONUS = 0.02
WEIGHTS = np.array([0.5, 0.5], np.float32)

# Words that ask, and small words. They say nothing about which article is meant.
_SMALL_WORDS = frozenset(
    """
    a an the of in on at to for from by with and or is are was were be been do does did has have
    had it its this that these those what which who whom whose when where why how many much long
    can could will would should not as than into about between during after before there their
    """.split()
)


# As in rewrite.py, the model copies the examples more than it follows the rules.
SEARCH_PROMPT = """\
Turn the question into a short English search query for Wikipedia: \
the full name of the subject, then what is asked about it. \
Translate every word into English. Never answer the question.

who invented the light bulb => light bulb inventor
why is there a leap year => leap year reason
who wrote war and peace => War and Peace author
Quelle est la population du Maroc ? => Morocco population
Pourquoi les volcans entrent en éruption ? => volcano eruption cause
how long does it take to boil water on everest => boiling water time Mount Everest
Qui a gagné la coupe du monde 2010 ? => 2010 FIFA World Cup winner
who sculpted the statue of david => statue of David sculptor
Combien de temps vit un éléphant d'Asie ? => Asian elephant lifespan
ما هي عاصمة المغرب؟ => Morocco capital
كيف تتكون الأمطار؟ => rain formation
متى انتهت الحرب الباردة؟ => Cold War end date"""

ANSWER_PROMPT = """\
You answer questions using only the numbered passages from Wikipedia.

- Write 1 to 4 short sentences of plain text, in {language}. Start with the answer itself.
- Put the number of the passage after each fact, like [1].
- Use only what the passages say, even if you know more.
- If the passages don't answer the question, say only that you couldn't find the answer."""


class Encyclopedia:
    name = "Wikipedia"

    def __init__(
        self,
        file: Path,
        embedder: Embedder,
        url: str = ollama.URL,
        intros: lancedb.table.Table | None = None,
    ):
        self._archive = Archive(file)
        self._intros = intros
        self._embedder, self._url = embedder, url
        self.book = file.stem
        self.size = f"{self._archive.filesize / 1e9:.0f} GB"

    def read_ahead(self) -> None:
        """Let the model read the instructions of `rephrase` before there is a question."""
        ollama.read_ahead(SEARCH_PROMPT, self._url)

    def rephrase(self, question: str) -> str:
        """The question as a short English search query."""
        answer = "".join(ollama.chat(SEARCH_PROMPT, f"{question} =>", MAX_QUERY, self._url))
        # It sometimes goes on after its answer, on a new line.
        first_line = answer.strip().split("\n")[0]
        return " ".join(first_line.split("=>")[-1].split()) or question

    def find(self, question: str, query: str) -> list[Source]:
        """The articles to answer from. Empty when nothing is close to the question."""
        articles = self.search(question, query)
        if min((a[0].distance for a in articles[:SOURCES]), default=1) > MAX_DISTANCE:
            return []
        best = articles[0][0]
        close = [a for a in articles[:SOURCES] if a[0].distance <= best.distance + MARGIN]
        sources = [Source(article[0], [article[0].text]) for article in close]
        # The first article also gets its next best passage and its introduction.
        introduction = [p for p in close[0] if p.number == 0]
        texts = {p.number: p.text for p in [*close[0][:2], *introduction]}
        sources[0] = Source(best, [texts[number] for number in sorted(texts)])
        return sources

    def answer(self, question: str, query: str, sources: Sequence[Source]) -> Iterator[str]:
        prompt = ANSWER_PROMPT.format(language=detect(question) or "the language of the question")
        return ollama.chat(prompt, user_message(question, sources), MAX_TOKENS, self._url)

    def search(self, question: str, query: str) -> list[list[Passage]]:
        """The closest passages of each article, best article first."""
        # An English question can name the article better than the query does: "sky blue".
        texts = [query] if detect(question) or question == query else [query, question]
        named = {path for text in texts for path in self._named(text)}
        articles = dict.fromkeys(path for text in texts for path in self._candidates(text))
        # The question itself counts too, because the query can miss its point.
        asked = np.stack([self._embedder.query(query), self._embedder.query(question)])
        if self._intros is not None:
            articles |= dict.fromkeys(self._similar(WEIGHTS @ asked))
        chunks = [(path, chunk) for path in articles for chunk in self.passages(path)]
        if not chunks:
            return []
        lexical = _bm25(
            _words(query), [_words(f"{c.title} {c.heading} {c.text}") for _, c in chunks]
        )
        chosen = set(np.argsort(-lexical, kind="stable")[:COMPARED].tolist())
        # The introduction says what an article is about, even when it shares few words.
        chosen |= {i for i, (_, chunk) in enumerate(chunks) if chunk.number == 0}
        compared = [chunks[i] for i in sorted(chosen)]
        vectors = self._embedder.passages(
            [f"{c.title}. {c.heading}. {c.text}" for _, c in compared], BATCH
        )
        distances = 1 - (vectors @ asked.T) @ WEIGHTS
        found: dict[str, list[Passage]] = {}
        for i in np.argsort(distances, kind="stable"):
            path, c = compared[i]
            passage = Passage(path, c.title, c.heading, c.text, c.number, float(distances[i]))
            found.setdefault(path, []).append(passage)
        return sorted(
            found.values(),
            key=lambda passages: passages[0].distance - self._bonus(passages[0].path, named),
        )

    def _bonus(self, path: str, named: Collection[str]) -> float:
        """The main article about something is usually the longest, and has the shortest name."""
        size = self._archive.get_entry_by_path(path).get_item().size
        return NAME_BONUS * (path in named) + SIZE_BONUS * math.log10(size)

    def passages(self, path: str) -> list[Chunk]:
        page = parse_article(bytes(self._archive.get_entry_by_path(path).get_item().content))
        return chunk_page(page.title, page.sections) if page else []

    def _candidates(self, query: str) -> list[str]:
        return list(dict.fromkeys([*self._named(query), *self._found(query)]))

    def _similar(self, vector: np.ndarray) -> list[str]:
        """Articles about the same thing, even in other words. Needs the index of intros."""
        # That index can come from a newer file, with articles that this one doesn't have.
        paths = similar(self._intros, vector, SIMILAR)
        return [path for path in paths if self._archive.has_entry_by_path(path)]

    def _named(self, query: str) -> list[str]:
        """Articles whose title, or another name of them, is part of the query."""
        words = re.findall(r"[^\s?!,;:\"|]+", query)
        paths: list[str] = []
        covered: set[int] = set()
        for length in range(min(LONGEST_NAME, len(words)), 0, -1):
            for start in range(len(words) - length + 1):
                span = set(range(start, start + length))
                name = words[start : start + length]
                if span <= covered or all(word.lower() in _SMALL_WORDS for word in name):
                    continue
                entry = self._by_name(name)
                if entry is not None:
                    covered |= span
                    paths.append(entry.path)
        return paths[:NAMED]

    def _by_name(self, words: Sequence[str]) -> Entry | None:
        capitals = [w if w.lower() in _SMALL_WORDS else w[0].upper() + w[1:] for w in words]
        for variant in (words, capitals):
            name = "_".join(variant)
            path = name[0].upper() + name[1:]
            if self._archive.has_entry_by_path(path):
                return self._article(self._archive.get_entry_by_path(path))
        return None

    def _article(self, entry: Entry) -> Entry:
        if entry.is_redirect:
            entry = entry.get_redirect_entry()
        item = entry.get_item()
        # The name of a section is a tiny page that sends the browser to the article.
        if item.size < REDIRECT_BYTES and (
            target := _REDIRECT.search(bytes(item.content).decode(errors="replace"))
        ):
            link = unquote(html.unescape(target[1]))
            path = normpath(join(dirname(entry.path), link))
            if self._archive.has_entry_by_path(path):
                return self._archive.get_entry_by_path(path)
        return entry

    def _found(self, query: str) -> list[str]:
        """The built-in search. Drops the last words until enough articles have all of them."""
        words = [w for w in re.findall(r"[\w'’.-]+", query) if w.lower() not in _SMALL_WORDS]
        while words:
            search = Searcher(self._archive).search(Query().set_query(" ".join(words)))
            if len(words) == 1 or search.get_estimated_matches() >= FOUND:
                return self._articles(map(str, search.get_results(0, FOUND * 5)))
            words.pop()
        return []

    def _articles(self, results: Iterable[str]) -> list[str]:
        """The first few articles among the results, each one once."""
        paths: dict[str, None] = {}
        for result in results:
            # Category pages only list other pages.
            if not result.startswith("Category:"):
                paths[self._article(self._archive.get_entry_by_path(result)).path] = None
            if len(paths) == FOUND:
                break
        return list(paths)


def _words(text: str) -> list[str]:
    found = re.findall(r"\w+", text.lower())
    # Very light stemming: "colors" and "color", "building" and "build".
    return [re.sub(r"(?<=\w{3})(?:ing|ed|es|s)$", "", w) for w in found if w not in _SMALL_WORDS]


def _bm25(query: Sequence[str], texts: Sequence[Sequence[str]]) -> np.ndarray:
    """How well each text matches the words of the query. Rare words count for more."""
    average = sum(map(len, texts)) / len(texts)
    counts = [Counter(text) for text in texts]
    scores = np.zeros(len(texts))
    for word in set(query):
        having = sum(word in count for count in counts)
        rarity = math.log(1 + (len(texts) - having + 0.5) / (having + 0.5))
        for i, count in enumerate(counts):
            n = count[word]
            scores[i] += rarity * n * 2.2 / (n + 1.2 * (0.25 + 0.75 * len(texts[i]) / average))
    return scores
