"""Build the search index: every passage of a library with its vector.

    python -m assistant.index ~/kiwix/zim/ifixit_en_all_2025-12.zim --data /mnt/data/rag

This takes hours on the server. It can be stopped at any time, and the same
command carries on where it stopped.
"""

import argparse
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import lancedb
import pyarrow as pa
import pyarrow.compute as pc
from lancedb.index import FTS, IvfSq
from libzim.reader import Archive

from assistant.chunk import Chunk, chunk_page
from assistant.embed import DIMENSIONS, Embedder
from assistant.ifixit import parse_page

# Saved this many passages at a time, so stopping loses a minute of work at most.
SAVE_EVERY = 256
LOG_SECONDS = 60
# Member profiles: more than half of iFixit's pages, with nothing to answer from.
SKIP = ("User/",)
KEYWORD_COLUMNS = ["title", "text"]
# Smaller tables are searched directly.
VECTOR_INDEX_ROWS = 10_000
PARTITIONS = 64

SCHEMA = pa.schema(
    [
        pa.field("vector", pa.list_(pa.float32(), DIMENSIONS)),
        pa.field("entry_id", pa.int32()),  # position in the ZIM file, used to carry on
        pa.field("path", pa.string()),  # Kiwix serves it at /content/<library>/<path>
        pa.field("title", pa.string()),
        pa.field("heading", pa.string()),
        pa.field("text", pa.string()),
        pa.field("number", pa.int32()),
    ]
)


@dataclass(frozen=True)
class IndexedPage:
    entry_id: int
    path: str
    chunks: list[Chunk]


def read_pages(archive: Archive, first_entry: int = 0) -> Iterator[IndexedPage]:
    """Yield the HTML pages from first_entry on, including those without text."""
    for entry_id in range(first_entry, archive.all_entry_count):
        entry = archive.get_entry_by_id(entry_id)
        if entry.is_redirect or entry.path.startswith(SKIP):
            continue
        item = entry.get_item()
        if not item.mimetype.startswith("text/html"):
            continue
        page = parse_page(bytes(item.content))
        chunks = chunk_page(page.title, page.sections) if page else []
        yield IndexedPage(entry_id, entry.path, chunks)


def searchable_text(chunk: Chunk) -> str:
    """What the vector is made from. The title says which device it's about."""
    return f"{chunk.title}. {chunk.heading}. {chunk.text}"


def build(archive: Archive, table: lancedb.table.Table, embedder: Embedder) -> None:
    first_entry = _next_entry(table)
    if first_entry:
        print(f"Carrying on after {table.count_rows():,} passages.", flush=True)
    # The article count leaves out the profiles, so it's the number of pages to read.
    progress = _Progress(archive.article_count, _pages_before(archive, first_entry))
    waiting: list[IndexedPage] = []
    for page in read_pages(archive, first_entry):
        progress.pages_read += 1
        waiting.append(page)
        if sum(len(p.chunks) for p in waiting) >= SAVE_EVERY:
            progress.passages += _save(table, embedder, waiting)
            waiting = []
            progress.log(page.path)
    _save(table, embedder, waiting)
    _index_keywords(table)
    _index_vectors(table)
    # Merges the many small saves into a few files, and adds new rows to the indexes.
    table.optimize()
    print(f"Done: {table.count_rows():,} passages.", flush=True)


def _next_entry(table: lancedb.table.Table) -> int:
    """The entry after the last saved one. Pages are saved whole and in order."""
    count = table.count_rows()
    if count == 0:
        return 0
    entries = table.search().select(["entry_id"]).limit(count).to_arrow()["entry_id"]
    return pc.max(entries).as_py() + 1


def _save(table: lancedb.table.Table, embedder: Embedder, pages: list[IndexedPage]) -> int:
    rows = [(page, chunk) for page in pages for chunk in page.chunks]
    if not rows:
        return 0
    vectors = embedder.passages([searchable_text(chunk) for _, chunk in rows])
    table.add(
        [
            {
                "vector": vector,
                "entry_id": page.entry_id,
                "path": page.path,
                "title": chunk.title,
                "heading": chunk.heading,
                "text": chunk.text,
                "number": chunk.number,
            }
            for (page, chunk), vector in zip(rows, vectors, strict=True)
        ]
    )
    return len(rows)


def indexed_columns(table: lancedb.table.Table) -> set[str]:
    return {column for index in table.list_indices() for column in index.columns}


def _index_vectors(table: lancedb.table.Table) -> None:
    """Store 8-bit copies of the vectors, a quarter of the size.

    Without them every question reads all the full vectors, which briefly takes
    750 MB of memory for iFixit.
    """
    if table.count_rows() >= VECTOR_INDEX_ROWS and "vector" not in indexed_columns(table):
        print("Indexing the vectors.", flush=True)
        table.create_index("vector", config=IvfSq(distance_type="dot", num_partitions=PARTITIONS))


def _index_keywords(table: lancedb.table.Table) -> None:
    indexed = indexed_columns(table)
    for column in KEYWORD_COLUMNS:
        if column not in indexed:
            print(f"Indexing the words of every {column}.", flush=True)
            table.create_index(column, config=FTS())


def _pages_before(archive: Archive, entry_id: int) -> int:
    """Pages an earlier run already read. Looks only at the file's directory, so it's quick."""
    entries = (archive.get_entry_by_id(i) for i in range(entry_id))
    return sum(
        not entry.is_redirect
        and not entry.path.startswith(SKIP)
        and entry.get_item().mimetype.startswith("text/html")
        for entry in entries
    )


class _Progress:
    """Logs the speed and the time left once a minute."""

    def __init__(self, total_pages: int, pages_before: int):
        self.total_pages, self.pages_before = total_pages, pages_before
        self.pages_read = self.passages = 0
        self._start = self._last_log = time.monotonic()

    def log(self, path: str) -> None:
        now = time.monotonic()
        if now - self._last_log < LOG_SECONDS:
            return
        self._last_log = now
        elapsed = now - self._start
        done = self.pages_before + self.pages_read
        hours_left = max(self.total_pages - done, 0) * elapsed / self.pages_read / 3600
        print(
            f"{done:,} of about {self.total_pages:,} pages, "
            f"{self.passages / elapsed:.1f} passages per second, "
            f"about {hours_left:.1f} hours left, at {path}",
            flush=True,
        )


def open_table(data: Path, library: str) -> lancedb.table.Table:
    database = lancedb.connect(data / "lancedb")
    return database.create_table(library, schema=SCHEMA, exist_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the search index for a ZIM file.")
    parser.add_argument("zim", type=Path)
    parser.add_argument("--data", type=Path, required=True, help="folder for the index and model")
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()
    if not args.zim.is_file():
        sys.exit(f"No such file: {args.zim}")
    # Never create it: if the data drive isn't mounted, this would fill the OS disk.
    if not args.data.is_dir():
        sys.exit(f"No such folder: {args.data}")

    embedder = Embedder(args.data / "models", args.threads)
    try:
        build(Archive(args.zim), open_table(args.data, args.zim.stem), embedder)
    except KeyboardInterrupt:
        sys.exit("\nStopped. Run the same command to carry on.")


if __name__ == "__main__":
    main()
