"""Find the passages that best match a question.

    python -m assistant.search "my laptop fan is loud" --data /mnt/data/rag

Two searches run and their rankings are merged. The keyword search is best at
exact names and model numbers. The vector search is best at everyday wording and
at questions in other languages.
"""

import argparse
import sys
import textwrap
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import lancedb
import numpy as np
from lancedb.query import MultiMatchQuery

from assistant.embed import Embedder
from assistant.fusion import reciprocal_rank_fusion
from assistant.index import KEYWORD_COLUMNS

LIBRARY = "ifixit_en_all_2025-12"
KIWIX = "http://debian:8090"
COLUMNS = ["path", "title", "heading", "text", "number"]
# Results taken from each search before merging.
CANDIDATES = 30


@dataclass(frozen=True)
class Passage:
    path: str
    title: str
    heading: str
    text: str
    number: int

    def url(self, kiwix: str, library: str) -> str:
        # Paths contain "+", which Kiwix expects as %2B.
        return f"{kiwix}/content/{library}/{quote(self.path)}"


def keyword_search(table: lancedb.table.Table, question: str, limit: int) -> list[Passage]:
    query = MultiMatchQuery(question, KEYWORD_COLUMNS)
    search = table.search(query, query_type="fts").select([*COLUMNS, "_score"])
    return _passages(search.limit(limit).to_list())


def vector_search(table: lancedb.table.Table, vector: np.ndarray, limit: int) -> list[Passage]:
    """Compares the question with every passage. For iFixit that takes under a second."""
    search = table.search(vector).distance_type("dot").select([*COLUMNS, "_distance"])
    return _passages(search.limit(limit).to_list())


def merge(rankings: Sequence[Sequence[Passage]], limit: int) -> list[Passage]:
    return [passage for passage, _ in reciprocal_rank_fusion(rankings)[:limit]]


def _passages(rows: list[dict]) -> list[Passage]:
    return [Passage(**{column: row[column] for column in COLUMNS}) for row in rows]


def open_library(data: Path, library: str) -> lancedb.table.Table:
    """Unlike the index step, never creates anything."""
    folder = data / "lancedb"
    if not (folder / f"{library}.lance").is_dir():
        sys.exit(f"No index for {library} in {folder}. Build it with assistant.index first.")
    table = lancedb.connect(folder).open_table(library)
    indexed = {column for index in table.list_indices() for column in index.columns}
    if not indexed.issuperset(KEYWORD_COLUMNS):
        sys.exit("The keyword index is missing. Run assistant.index again to add it.")
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description="Search a library.")
    parser.add_argument("question")
    parser.add_argument("--data", type=Path, required=True, help="folder with the index and model")
    parser.add_argument("--library", default=LIBRARY)
    parser.add_argument("--kiwix", default=KIWIX, help="address used in the links")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()

    table = open_library(args.data, args.library)
    embedder = Embedder(args.data / "models", args.threads)

    start = time.perf_counter()
    keywords = keyword_search(table, args.question, CANDIDATES)
    keywords_done = time.perf_counter()
    vectors = vector_search(table, embedder.query(args.question), CANDIDATES)
    vectors_done = time.perf_counter()

    for place, passage in enumerate(merge([keywords, vectors], args.limit), 1):
        found_by = ", ".join(
            f"{name} #{ranking.index(passage) + 1}"
            for name, ranking in (("keywords", keywords), ("vectors", vectors))
            if passage in ranking
        )
        print(f"{place}. {passage.title} - {passage.heading} ({found_by})")
        print(f"   {passage.url(args.kiwix, args.library)}")
        print(textwrap.indent(textwrap.shorten(passage.text, 200, placeholder=" ..."), "   "))
        print()
    print(
        f"Keywords {keywords_done - start:.2f} s, vectors {vectors_done - keywords_done:.2f} s",
    )


if __name__ == "__main__":
    main()
