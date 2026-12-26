# Dot

Ask how to fix something, and Dot answers from an offline copy of iFixit, with a link to every page it used. No cloud and no GPU: the search and the language model both run on my [home server](https://github.com/RamySouilem/homelab), an old laptop with 2 cores and 8 GB of RAM.

![Dot's start page: "What needs fixing?" next to a drawing of a phone taken apart, with numbered yellow dots on its parts](docs/dot.png)

You can ask in English, French or Arabic, even though the library itself is only in English.

## How it works

1. A small language model turns the question into a short English search query. "Mon Xperia XZ1 Compact ne vibre plus" becomes "Xperia XZ1 Compact vibration issue".
2. A keyword search and two vector searches look through 332,301 passages, and their rankings are merged.
3. The same model reads the three best pages and writes a few sentences, with numbered sources.

**Built with** Python, FastAPI, LanceDB and Ollama (Qwen 3.5, 2B) on the server, and React and TypeScript for the page.

## What I learned

- **Measure before tuning.** I wrote [82 test questions](questions/ifixit.jsonl) first. Rewriting the question and showing each page only once took the right page into the top 5 for 32 questions out of 36, up from 25. On the 36 I had set aside for the end, it was 31.
- **A small model needs a small job.** Asked to translate repair steps, it turned "rubber feet" into "gloves". So Dot names the guide, the tools and the difficulty, and sends you to iFixit for the steps.
- **A slow answer needs an honest wait.** An answer can take a minute on this hardware. The page shows the sources as soon as they're found, and which step is really running.

Dot can still be wrong, so check the linked guide before you pick up a screwdriver. Next up is Wikipedia.

There's more in [how it works](docs/how-it-works.md), including how I chose the embedding model.

## Running it

You need Python 3.12, Node, Ollama with `qwen3.5:2b-q4_K_M`, and the iFixit file from [Kiwix](https://kiwix.org).

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
npm --prefix web ci && npm --prefix web run build

python -m assistant.index ~/kiwix/zim/ifixit_en_all_2025-12.zim --data /mnt/data/rag
python -m assistant.server --data /mnt/data/rag --web web/dist
```

Indexing took about 6.5 hours on my server. You can stop it at any time, and the same command carries on where it left off. After that, Dot is at http://127.0.0.1:8100. There's no login, so don't open it to a network you don't trust.

You can also use it from the terminal:

```
python -m assistant.search "my laptop fan is loud" --data /mnt/data/rag
python -m assistant.ask "how do I replace the battery of an LG G5" --data /mnt/data/rag
```

The checks are `ruff check . && ruff format --check . && pytest`, and `npm --prefix web test` for the page. To work on the page, run the server and `npm --prefix web run dev`.

## Credits

The answers come from [iFixit](https://www.ifixit.com)'s guides. The progress indicator is LatticeLoader from [React Bits](https://reactbits.dev), under [its own licence](web/src/react-bits/LICENSE.md).
