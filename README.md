# offline-assistant

Ask a question, get an answer from an offline library, with links to the pages it came from. Everything runs on my [home server](https://github.com/RamySouilem/homelab): a laptop with 2 cores, 8 GB of RAM and no GPU.

It will search iFixit's repair guides first, then Wikipedia, both already on the server as [Kiwix](https://kiwix.org) files.

## Checking a library

This reads a sample of a ZIM file and estimates how many passages there are to index:

```
nice -n 19 python -m assistant.survey ~/kiwix/zim/ifixit_en_all_2025-12.zim
```

## Building the index

```
nice -n 19 python -m assistant.index ~/kiwix/zim/ifixit_en_all_2025-12.zim --data /mnt/data/rag
```

This takes hours. It logs its speed every minute, and it can be stopped at any time: the same command carries on where it stopped. The first run downloads the embedding model (135 MB), and after that everything works offline.

When every passage is saved, it also indexes their words for the keyword search.

### Why this embedding model

I compared three models on 34 real iFixit pages and 29 questions in English, French and Arabic, using two CPU cores:

| Model | Right page first | Arabic only | Passages per second |
|---|---|---|---|
| **multilingual-e5-small, 8-bit** | 28 of 29 | 6 of 6 | 39 |
| multilingual-e5-small | 28 of 29 | 6 of 6 | 12 |
| granite-embedding-97m-multilingual-r2 | 26 of 29 | 6 of 6 | 13 |
| granite-embedding-97m-multilingual-r2, 8-bit | 22 of 29 | 4 of 6 | 14 |
| bge-small-en-v1.5 | 24 of 29 | 2 of 6 | 19 |

The test is small, so it only settles the first version. The speeds are from a newer CPU than the server's.

## Searching

```
python -m assistant.search "my laptop fan is loud" --data /mnt/data/rag
```

It prints the best passages with a link to each page in Kiwix, and shows which search found them. A keyword search and a vector search both run, and [reciprocal rank fusion](src/assistant/fusion.py) merges their rankings.

The keyword search runs on the passages rather than through Kiwix's own search. Kiwix finds whole pages and wants every word to match, which few everyday questions do.

## Measuring the search

```
python -m assistant.evaluate questions/ifixit.jsonl --data /mnt/data/rag
```

[The questions](questions/ifixit.jsonl) are in English, French and Arabic, each with the page that answers it. The command shows how often that page is in the top 5 for the keyword search, the vector search and both together, and lists the questions that miss.

It uses the "tune" half by default. The "test" half (`--split test`) is only for checking the final choice. Ten questions have no answer in the library, to test later that the assistant says so.

## Development

Needs Python 3.12 or newer.

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
```
