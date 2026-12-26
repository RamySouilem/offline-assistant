"""Turn the introduction of every Wikipedia article into a vector.

    python -m assistant.intros wikipedia_en_all_mini_2026-09.zim --data /mnt/data/rag

The search inside Wikipedia's file only finds articles that share words with the
question. This index finds articles about the same thing in other words. It only
proposes articles: their text is still read from the file that Dot answers from.

This takes days on the server. It can be stopped at any time, and the same command
carries on where it stopped. Dot starts using the index once it's complete.
"""

import argparse
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import islice
from math import isqrt
from pathlib import Path

import lancedb
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
from lancedb.index import IvfSq
from libzim.reader import Archive

from assistant.embed import DIMENSIONS, Embedder
from assistant.index import VECTOR_INDEX_ROWS, indexed_columns
from assistant.wikipedia import parse_article

TABLE = "wikipedia-intros"
# The start of the introduction says what an article is about. Reading more of it makes
# the index take much longer.
CHARACTERS = 300
# Such short texts are fastest in larger batches.
BATCH = 32
# A few minutes of work on the server, so stopping never loses more than that.
SAVE_EVERY = 4096
LOG_SECONDS = 60
# Smaller pages are only names that lead to an article.
SMALLEST_PAGE = 1000
# Groups of vectors read for each search. More finds a little more, and takes longer.
PROBES = 40
# Next to nothing: the groups stay in the system's file cache, which other programs can
# reclaim. Keeping them in this program as well took 120 MB and saved 10 ms per search.
CACHE_BYTES = 1_000_000

SCHEMA = pa.schema(
    [
        pa.field("vector", pa.list_(pa.float16(), DIMENSIONS)),
        pa.field("path", pa.string()),
        pa.field("position", pa.int32()),  # place in the file, used to carry on
    ]
)


@dataclass(frozen=True)
class Intro:
    position: int
    path: str
    text: str


def read_intros(archive: Archive, first: int = 0) -> Iterator[Intro]:
    """The start of every article, in the order that the file is fastest to read."""
    for position, entry in enumerate(islice(archive.iter_efficient(), first, None), first):
        if entry.is_redirect or entry.path.startswith("Category:"):
            continue
        item = entry.get_item()
        if not item.mimetype.startswith("text/html") or item.size < SMALLEST_PAGE:
            continue
        page = parse_article(bytes(item.content))
        if page:
            text = f"{page.title}. {page.sections[0].text}"[:CHARACTERS]
            yield Intro(position, entry.path, text)


def build(archive: Archive, table: lancedb.table.Table, embedder: Embedder) -> None:
    first = _next_position(table)
    if first:
        print(f"Carrying on after {table.count_rows():,} articles.", flush=True)
    # Most entries are redirects, and those take no time.
    entries = islice(archive.iter_efficient(), first, None)
    progress = _Progress(sum(not entry.is_redirect for entry in entries))
    waiting: list[Intro] = []
    for intro in read_intros(archive, first):
        waiting.append(intro)
        if len(waiting) == SAVE_EVERY:
            _save(table, embedder, waiting)
            progress.log(len(waiting))
            waiting = []
    if waiting:
        _save(table, embedder, waiting)
    rows = table.count_rows()
    if rows >= VECTOR_INDEX_ROWS and "vector" not in indexed_columns(table):
        # Merges the many small saves, and deletes them. Dot doesn't read them yet.
        table.optimize(cleanup_older_than=timedelta(0))
        print("Indexing the vectors.", flush=True)
        table.create_index("vector", config=IvfSq(distance_type="dot", num_partitions=isqrt(rows)))
    print(f"Done: {rows:,} articles.", flush=True)


def _next_position(table: lancedb.table.Table) -> int:
    count = table.count_rows()
    if count == 0:
        return 0
    positions = table.search().select(["position"]).limit(count).to_arrow()["position"]
    return pc.max(positions).as_py() + 1


def _save(table: lancedb.table.Table, embedder: Embedder, intros: Sequence[Intro]) -> None:
    vectors = embedder.passages([intro.text for intro in intros], BATCH).astype(np.float16)
    columns = [
        pa.FixedSizeListArray.from_arrays(pa.array(vectors.ravel()), DIMENSIONS),
        pa.array([intro.path for intro in intros]),
        pa.array([intro.position for intro in intros], pa.int32()),
    ]
    table.add(pa.table(columns, schema=SCHEMA))


class _Progress:
    """Logs the speed and the time left once a minute."""

    def __init__(self, pages: int):
        self.pages = pages
        self.done = 0
        self._start = self._last_log = time.monotonic()

    def log(self, articles: int) -> None:
        self.done += articles
        now = time.monotonic()
        if now - self._last_log < LOG_SECONDS:
            return
        self._last_log = now
        speed = self.done / (now - self._start)
        left = max(self.pages - self.done, 0)
        print(
            f"{self.done:,} articles done, about {left:,} left, {speed:.1f} per second, "
            f"about {left / speed / 3600:.1f} hours left",
            flush=True,
        )


def open_intros(data: Path) -> lancedb.table.Table | None:
    """The finished index, or None. Searching an unfinished one would read all of it."""
    folder = data / "lancedb"
    if not (folder / f"{TABLE}.lance").is_dir():
        return None
    session = lancedb.Session(index_cache_size_bytes=CACHE_BYTES)
    table = lancedb.connect(folder, session=session).open_table(TABLE)
    return table if "vector" in indexed_columns(table) else None


def similar(table: lancedb.table.Table, vector: np.ndarray, limit: int) -> list[str]:
    """The articles whose introduction is closest to the vector."""
    search = table.search(vector).distance_type("dot").select(["path", "_distance"])
    return [row["path"] for row in search.nprobes(PROBES).limit(limit).to_list()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Index the introductions of Wikipedia.")
    parser.add_argument("zim", type=Path, help="the 'mini' Wikipedia file is enough")
    parser.add_argument("--data", type=Path, required=True, help="folder for the index and model")
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()
    if not args.zim.is_file():
        sys.exit(f"No such file: {args.zim}")
    # Never create it: if the data drive isn't mounted, this would fill the OS disk.
    if not args.data.is_dir():
        sys.exit(f"No such folder: {args.data}")

    # A half-finished index can only be continued with the same file.
    name = args.data / "lancedb" / f"{TABLE}.source"
    if name.exists() and name.read_text() != args.zim.name:
        sys.exit(f"The index was started with {name.read_text()}. Use that file, or delete it.")
    name.parent.mkdir(exist_ok=True)
    name.write_text(args.zim.name)

    embedder = Embedder(args.data / "models", args.threads)
    table = lancedb.connect(name.parent).create_table(TABLE, schema=SCHEMA, exist_ok=True)
    try:
        build(Archive(args.zim), table, embedder)
    except KeyboardInterrupt:
        sys.exit("\nStopped. Run the same command to carry on.")


if __name__ == "__main__":
    main()
