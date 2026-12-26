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

When every passage is saved, it also indexes their words for the keyword search, and stores 8-bit copies of the vectors, which take less memory to search.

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

It prints the best pages with a link to each in Kiwix, and shows which search found them.

1. A small language model in [Ollama](https://ollama.com) [rewrites the question](src/assistant/rewrite.py) as a short English query. "Mon Xperia XZ1 Compact ne vibre plus" becomes "Xperia XZ1 Compact vibration issue".
2. A keyword search and a vector search run on that query, and a second vector search on the original question.
3. [Reciprocal rank fusion](src/assistant/fusion.py) merges the three rankings.

If Ollama isn't running, it searches with the question as it is.

The keyword search runs on the passages rather than through Kiwix's own search. Kiwix finds whole pages and wants every word to match, which few everyday questions do.

## The web page

```
npm --prefix web ci && npm --prefix web run build
python -m assistant.server --data /mnt/data/rag --web web/dist
```

It listens on http://127.0.0.1:8100. There's no login, so don't open it to a network you don't trust.

The [page](web/src) is React and TypeScript, and the [server](src/assistant/server.py) is FastAPI. The source links appear as soon as the search is done, and the answer is streamed below them as the model writes it. The CPU can only write one answer at a time, so other questions wait for their turn. Stopping a question or closing the page frees that turn.

An answer takes up to a minute, so the page always shows what is really happening: the question appears at once, placeholders hold the place of the answer and its sources, and four steps (rephrase, search, read, write) fill up as the server reports them. The bar inside a step only moves with time. Earlier answers fold away when the next question is asked. Pasted questions are cleaned up: spacing, invisible characters, Arabic digits and length.

The server needs about 700 MB of memory, on top of the language model in Ollama. These settings keep it from growing after each question:

```
MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=1000000 MALLOC_MMAP_THRESHOLD_=1000000
```

The page is called Dot, after the yellow dot that marks every source. It looks like a service manual: the yellow numbered balloons that tie a drawing to its parts list are the citations, and yellow is used for nothing else. The fonts, Kufam and IBM Plex Sans Arabic, cover English, French and Arabic, and are part of the build, so the page works without internet. The progress indicator is [LatticeLoader](web/src/react-bits/LatticeLoader.tsx) from [React Bits](https://reactbits.dev), under [its own licence](web/src/react-bits/LICENSE.md).

To work on the page, run the server and `npm --prefix web run dev`.

## Asking a question in the terminal

```
python -m assistant.ask "how do I replace the battery of an LG G5" --data /mnt/data/rag
```

The model gets passages from the three best pages and writes a few sentences, citing the pages by number. The links to those pages follow the answer.

- **It doesn't retell repair steps.** It names the guide, the tools, the difficulty and the time, and links to the guide with its pictures. In tests, the 2B model mistranslated steps into French and Arabic, for example "rubber feet" as "gloves".
- **It can say that it doesn't know.** If no passage is close to the question, the model isn't asked at all. Otherwise it's told to say when the pages don't answer.
- **It can still be wrong.** Check the linked page before a repair.

## Measuring the search

```
python -m assistant.evaluate questions/ifixit.jsonl --data /mnt/data/rag
```

[The questions](questions/ifixit.jsonl) are in English, French and Arabic, each with the page that answers it. The command shows how often that page is in the top 5 for each search and for the merged result, and lists the questions that miss.

It uses the "tune" half by default. The "test" half (`--split test`) is only for checking the final choice. On the 36 "tune" questions, rewriting and showing each page once raised the score from 25 to 33 in the top 5:

| | English | French | Arabic |
|---|---|---|---|
| Keywords and vectors for the question as asked | 16 of 20 | 5 of 9 | 4 of 7 |
| With the rewriting | 18 of 20 | 8 of 9 | 7 of 7 |

These settings were chosen on the same questions, so expect a slightly lower score on new ones.

Ten questions have no answer in the library, to test later that the assistant says so.

## Development

Needs Python 3.12 or newer.

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
```
