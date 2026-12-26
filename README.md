# Dot

Ask Dot a question, and it answers from an offline copy of Wikipedia, or of iFixit when something needs fixing, with a link to every page it used. No cloud and no GPU: the search and the language model both run on my [home server](https://github.com/RamySouilem/homelab), an old laptop with 2 cores and 8 GB of RAM.

![Dot's start page: "What do you want to know?" next to a drawing of a page, a map and an open phone, with a numbered yellow dot on each](docs/dot.png)

You can ask in English, French or Arabic, even though both libraries are only in English. Follow-up questions work too: after an answer about Michelangelo, "when was he born" is enough.

## How it works

1. Dot compares the question with a few examples to choose a library: iFixit for repairs, Wikipedia for the rest. If the first one has nothing, it tries the other.
2. A small language model turns the question into a short English search query. "Mon Xperia XZ1 Compact ne vibre plus" becomes "Xperia XZ1 Compact vibration issue".
3. For iFixit, a keyword search and two vector searches look through 332,301 passages, and their rankings are merged. Wikipedia is too big to index whole on this laptop, so the search built into its file proposes articles, and Dot picks the best passages from those. An [optional index](docs/how-it-works.md#optional-an-index-of-the-introductions) of only the introductions helps when a question uses other words than the article.
4. The language model reads up to three pages, or just the first when it's clearly the guide for your device, and writes a few sentences with numbered sources.

**Built with** Python, FastAPI, LanceDB and Ollama (Qwen 3.5, 2B) on the server, and React and TypeScript for the page.

## What I learned

- **Measure before tuning.** I wrote [82 test questions](questions/ifixit.jsonl) first. Rewriting the question and showing each page only once took the right page into the top 5 for 32 questions out of 36, up from 25. On the 36 I had set aside for the end, it was 31.
- **Use what's already there.** Indexing all of Wikipedia would take this CPU weeks. Its file already has a keyword search, which is poor at ranking but good enough to suggest a dozen articles. Comparing only their passages, and preferring the main article about something, put the right one first for 35 of 40 [new questions](questions/wikipedia.jsonl), in a Wikipedia of a million articles.
- **A small model needs a small job.** Asked to translate repair steps, it turned "rubber feet" into "gloves". So Dot names the guide, the tools and the difficulty, and sends you to iFixit for the steps. It also kept saying a guide was missing while looking straight at it, so plain code now checks whether the device matches.
- **A slow answer needs an honest wait.** An answer can take a minute on this hardware. The page shows which step is really running, with the sources and a passage to read as soon as they're found. The model already loads and reads its instructions while you type, and a repeated question gets its earlier answer at once.
- **Faster isn't always better.** Giving the model less to read saved seconds, but right answers on 80 Wikipedia questions dropped from 74 to 70. I kept the text, and let the model read its fixed instructions before you ask instead.
- **Made-up questions only go so far.** Every answer has 👍 and 👎 buttons, so real questions can [become tests too](docs/how-it-works.md#learning-from-real-questions).

Dot can still be wrong, so check the linked page, especially before you pick up a screwdriver.

There's more in [how it works](docs/how-it-works.md), including how I chose the embedding model.

## Running it

You need Python 3.12 or newer, Node, [Ollama](https://ollama.com), [kiwix-serve](https://github.com/kiwix/kiwix-tools) and two files from [Kiwix](https://download.kiwix.org/zim/): `ifixit_en_all`, and any English Wikipedia (`wikipedia_en_top_nopic` is a good small one).

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
npm --prefix web ci && npm --prefix web run build
ollama pull qwen3.5:2b-q4_K_M

mkdir -p ~/dot-data
python -m assistant.index ifixit_en_all_2025-12.zim --data ~/dot-data

kiwix-serve --port 8090 ifixit_en_all_2025-12.zim wikipedia_en_top_nopic_2026-12.zim &
python -m assistant.server --data ~/dot-data --web web/dist --kiwix http://localhost:8090 \
  --wikipedia wikipedia_en_top_nopic_2026-12.zim
```

Indexing iFixit took about 6.5 hours on my server, and Wikipedia needs no indexing. You can stop it at any time, and the same command carries on where it left off. After that, Dot is at http://127.0.0.1:8100. There's no login, so don't open it to a network you don't trust.

The source links open in Kiwix, at the address given with `--kiwix`. If your iFixit file has another date in its name, add `--library` with that name, without `.zim`.

You can also use it from the terminal:

```
python -m assistant.search "my laptop fan is loud" --data ~/dot-data --kiwix http://localhost:8090
python -m assistant.ask "how do I replace the battery of an LG G5" --data ~/dot-data --kiwix http://localhost:8090
```

The checks are `ruff check . && ruff format --check . && pytest`, and `npm --prefix web test` for the page. To work on the page, run the server and `npm --prefix web run dev`.

## Credits and licence

The code is under the [MIT licence](LICENSE), apart from the progress indicator below. The answers come from [Wikipedia](https://en.wikipedia.org), under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/), and from [iFixit](https://www.ifixit.com)'s guides, under [CC BY-NC-SA](https://creativecommons.org/licenses/by-nc-sa/3.0/). Neither is part of this repository. The progress indicator is LatticeLoader from [React Bits](https://reactbits.dev), under [its own licence](web/src/react-bits/LICENSE.md).
