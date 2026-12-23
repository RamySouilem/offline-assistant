# offline-assistant

Ask a question, get an answer from an offline library, with links to the pages it came from. Everything runs on my [home server](https://github.com/RamySouilem/homelab): a laptop with 2 cores, 8 GB of RAM and no GPU.

It will search iFixit's repair guides first, then Wikipedia, both already on the server as [Kiwix](https://kiwix.org) files.

## Checking a library

This reads a sample of a ZIM file and estimates how many passages there are to index:

```
nice -n 19 python -m assistant.survey ~/kiwix/zim/ifixit_en_all_2025-12.zim
```

## Development

Needs Python 3.12 or newer.

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
```
