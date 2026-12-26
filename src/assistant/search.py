"""Find the passages that best match a question.

    python -m assistant.search "my laptop fan is loud" --data /mnt/data/rag

The language model first turns the question into a short English query. Three
searches run and their rankings are merged: keywords and vectors for the query,
and vectors for the question as it was asked, in case the query got a name wrong.
"""

import argparse
import sys
import textwrap
import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import quote

import lancedb
import numpy as np
from lancedb.query import MultiMatchQuery

from assistant import ollama
from assistant.embed import Embedder
from assistant.fusion import reciprocal_rank_fusion
from assistant.index import KEYWORD_COLUMNS, PARTITIONS, indexed_columns
from assistant.rewrite import rewrite

LIBRARY = "ifixit_en_all_2025-12"
KIWIX = "http://debian:8090"
COLUMNS = ["path", "title", "heading", "text", "number"]
# Results taken from each search before merging.
CANDIDATES = 30
# Lower than the usual 60, so first places count for more. Chosen on the "tune" questions.
FUSION_K = 10


@dataclass(frozen=True)
class Passage:
    path: str
    title: str
    heading: str
    text: str
    number: int
    # From the vector search: 0 is the same meaning. Not part of what the passage is.
    distance: float | None = field(default=None, compare=False)

    def url(self, kiwix: str, library: str) -> str:
        # Paths contain "+", which Kiwix expects as %2B.
        return f"{kiwix}/content/{library}/{quote(self.path)}"


def keyword_search(table: lancedb.table.Table, question: str, limit: int) -> list[Passage]:
    query = MultiMatchQuery(question, KEYWORD_COLUMNS)
    search = table.search(query, query_type="fts").select([*COLUMNS, "_score"])
    return _passages(search.limit(limit).to_list())


def vector_search(table: lancedb.table.Table, vector: np.ndarray, limit: int) -> list[Passage]:
    """Compares the question with every passage, using the 8-bit vectors when there are any.

    The best candidates are then compared again with their full vectors. In a test with
    332,000 vectors, that gave the same 30 results as comparing the full vectors only.
    """
    search = table.search(vector).distance_type("dot").select([*COLUMNS, "_distance"])
    rows = search.nprobes(PARTITIONS).refine_factor(3).limit(limit).to_list()
    return [
        replace(passage, distance=row["_distance"])
        for passage, row in zip(_passages(rows), rows, strict=True)
    ]


def merge(rankings: Sequence[Sequence[Passage]], limit: int) -> list[Passage]:
    """The best passage of each page, so one long page can't fill the results."""
    pages: dict[str, Passage] = {}
    for passage, _ in reciprocal_rank_fusion(rankings, FUSION_K):
        pages.setdefault(passage.path, passage)
    return list(pages.values())[:limit]


def all_searches(
    table: lancedb.table.Table, embedder: Embedder, question: str, query: str
) -> dict[str, list[Passage]]:
    """The ranking of each search. The query is the question rewritten in English."""
    rankings = {
        "keywords": keyword_search(table, query, CANDIDATES),
        "vectors": vector_search(table, embedder.query(query), CANDIDATES),
    }
    # Keywords of the original question are left out: in French they mostly match
    # common words of the few French pages.
    if query != question:
        rankings["question"] = vector_search(table, embedder.query(question), CANDIDATES)
    return rankings


def _passages(rows: list[dict]) -> list[Passage]:
    return [Passage(**{column: row[column] for column in COLUMNS}) for row in rows]


def open_library(data: Path, library: str) -> lancedb.table.Table:
    """Unlike the index step, never creates anything."""
    folder = data / "lancedb"
    if not (folder / f"{library}.lance").is_dir():
        sys.exit(f"No index for {library} in {folder}. Build it with assistant.index first.")
    table = lancedb.connect(folder).open_table(library)
    if not indexed_columns(table).issuperset(KEYWORD_COLUMNS):
        sys.exit("The keyword index is missing. Run assistant.index again to add it.")
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description="Search a library.")
    parser.add_argument("question")
    parser.add_argument("--data", type=Path, required=True, help="folder with the index and model")
    parser.add_argument("--library", default=LIBRARY)
    parser.add_argument("--kiwix", default=KIWIX, help="address used in the links")
    parser.add_argument("--ollama", default=ollama.URL)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()

    table = open_library(args.data, args.library)
    embedder = Embedder(args.data / "models", args.threads)

    start = time.perf_counter()
    try:
        query = rewrite(args.question, args.ollama)
    except OSError as error:
        print(f"Searching without the language model: {error}", file=sys.stderr)
        query = args.question
    rewritten = time.perf_counter()
    rankings = all_searches(table, embedder, args.question, query)
    searched = time.perf_counter()

    print(f"Searched for: {query}\n")
    for place, passage in enumerate(merge(list(rankings.values()), args.limit), 1):
        found_by = ", ".join(
            f"{name} #{ranking.index(passage) + 1}"
            for name, ranking in rankings.items()
            if passage in ranking
        )
        print(f"{place}. {passage.title} - {passage.heading} ({found_by})")
        print(f"   {passage.url(args.kiwix, args.library)}")
        print(textwrap.indent(textwrap.shorten(passage.text, 200, placeholder=" ..."), "   "))
        print()
    print(f"Rewriting {rewritten - start:.1f} s, searching {searched - rewritten:.1f} s")


if __name__ == "__main__":
    main()
