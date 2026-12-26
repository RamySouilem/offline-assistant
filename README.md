# Dot

Ask how to fix something, and Dot answers from an offline copy of iFixit, with a link to every page it used. No cloud and no GPU: the search and the language model both run on my [home server](https://github.com/RamySouilem/homelab), an old laptop with 2 cores and 8 GB of RAM.

![Dot's start page: "What needs fixing?" next to a drawing of a phone taken apart, with numbered yellow dots on its parts](docs/dot.png)

You can ask in English, French or Arabic, even though the library itself is only in English.

## How it works

1. A small language model turns the question into a short English search query. "Mon Xperia XZ1 Compact ne vibre plus" becomes "Xperia XZ1 Compact vibration issue".
2. A keyword search and two vector searches look through 332,301 passages, and their rankings are merged.
3. The same model reads the best page, or the best three if it isn't clearly about the right device, and writes a few sentences with numbered sources.

**Built with** Python, FastAPI, LanceDB and Ollama (Qwen 3.5, 2B) on the server, and React and TypeScript for the page.

## What I learned

- **Measure before tuning.** I wrote [82 test questions](questions/ifixit.jsonl) first. Rewriting the question and showing each page only once took the right page into the top 5 for 32 questions out of 36, up from 25. On the 36 I had set aside for the end, it was 31.
- **A small model needs a small job.** Asked to translate repair steps, it turned "rubber feet" into "gloves". So Dot names the guide, the tools and the difficulty, and sends you to iFixit for the steps. It also kept saying a guide was missing while looking straight at it, so plain code now checks whether the device matches.
- **A slow answer needs an honest wait.** An answer can take a minute on this hardware. The page shows the sources as soon as they're found, and which step is really running.
- **Made-up questions only go so far.** Every answer has 👍 and 👎 buttons, so real questions can [become tests too](docs/how-it-works.md#learning-from-real-questions).

Dot can still be wrong, so check the linked guide before you pick up a screwdriver. Next up is Wikipedia.

There's more in [how it works](docs/how-it-works.md), including how I chose the embedding model.

## Running it

You need Python 3.12 or newer, Node, [Ollama](https://ollama.com), [kiwix-serve](https://github.com/kiwix/kiwix-tools) and the `ifixit_en_all` file from [Kiwix](https://download.kiwix.org/zim/ifixit/).

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
npm --prefix web ci && npm --prefix web run build
ollama pull qwen3.5:2b-q4_K_M

mkdir -p ~/dot-data
python -m assistant.index ifixit_en_all_2025-12.zim --data ~/dot-data

kiwix-serve --port 8090 ifixit_en_all_2025-12.zim &
python -m assistant.server --data ~/dot-data --web web/dist --kiwix http://localhost:8090
```

Indexing took about 6.5 hours on my server. You can stop it at any time, and the same command carries on where it left off. After that, Dot is at http://127.0.0.1:8100. There's no login, so don't open it to a network you don't trust.

The source links open in Kiwix, at the address given with `--kiwix`. If your iFixit file has another date in its name, add `--library` with that name, without `.zim`.

You can also use it from the terminal:

```
python -m assistant.search "my laptop fan is loud" --data ~/dot-data --kiwix http://localhost:8090
python -m assistant.ask "how do I replace the battery of an LG G5" --data ~/dot-data --kiwix http://localhost:8090
```

The checks are `ruff check . && ruff format --check . && pytest`, and `npm --prefix web test` for the page. To work on the page, run the server and `npm --prefix web run dev`.

## Credits and licence

The code is under the [MIT licence](LICENSE), apart from the progress indicator below. The answers come from [iFixit](https://www.ifixit.com)'s guides, which are under [CC BY-NC-SA](https://creativecommons.org/licenses/by-nc-sa/3.0/) and aren't part of this repository. The progress indicator is LatticeLoader from [React Bits](https://reactbits.dev), under [its own licence](web/src/react-bits/LICENSE.md).
