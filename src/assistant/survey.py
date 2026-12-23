"""Estimate how much text a library holds before spending hours indexing it.

    python -m assistant.survey ~/kiwix/zim/ifixit_en_all_2025-12.zim

Reads a random sample of the file's entries and scales the counts up.
"""

import argparse
import random
import sys
import time
from collections import Counter
from pathlib import Path

from libzim.reader import Archive

from assistant.chunk import chunk_page
from assistant.ifixit import parse_page


def survey(archive: Archive, sample_size: int, seed: int = 1) -> dict:
    """Count pages and passages in a random sample of the archive's entries."""
    total = archive.all_entry_count
    sample_size = min(sample_size, total)
    # In file order, so a spinning disk isn't sent back and forth.
    ids = sorted(random.Random(seed).sample(range(total), sample_size))
    pages, skipped = Counter(), Counter()
    passages = words = 0
    start = time.monotonic()
    for entry_id in ids:
        entry = archive.get_entry_by_id(entry_id)
        if entry.is_redirect:
            continue
        item = entry.get_item()
        if not item.mimetype.startswith("text/html"):
            continue
        page = parse_page(bytes(item.content))
        if page is None:
            skipped[entry.path.split("/")[0]] += 1
            continue
        pages[page.kind] += 1
        chunks = chunk_page(page.title, page.sections)
        passages += len(chunks)
        words += sum(len(chunk.text.split()) for chunk in chunks)
    return {
        "scale": total / sample_size,
        "entries": total,
        "sample": sample_size,
        "pages": pages,
        "skipped": skipped,
        "passages": passages,
        "words": words,
        "seconds": time.monotonic() - start,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate how much text a ZIM file holds.")
    parser.add_argument("zim", type=Path)
    parser.add_argument("--sample", type=int, default=20_000, help="entries to look at")
    args = parser.parse_args()
    if not args.zim.is_file():
        sys.exit(f"No such file: {args.zim}")

    result = survey(Archive(args.zim), args.sample)
    scale = result["scale"]
    print(f"Looked at {result['sample']:,} of {result['entries']:,} entries. Estimates for all:")
    for kind, count in result["pages"].most_common():
        print(f"  {kind} pages with text: about {count * scale:,.0f}")
    for folder, count in result["skipped"].most_common(8):
        print(f"  skipped under {folder}/: about {count * scale:,.0f}")
    print(f"  passages to index: about {result['passages'] * scale:,.0f}")
    if result["passages"]:
        print(f"  words per passage: {result['words'] / result['passages']:.0f}")
    print(f"  reading and splitting: about {result['seconds'] * scale / 60:,.0f} minutes")


if __name__ == "__main__":
    main()
