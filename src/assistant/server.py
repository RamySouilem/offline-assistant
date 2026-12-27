"""The web page and the API behind it.

    python -m assistant.server --data /mnt/data/rag --web web/dist

There is no login, so it only listens on this machine by default. Tailscale makes
it reachable from the household's own devices.
"""

import argparse
import asyncio
import json
import sys
import threading
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Annotated

import uvicorn
from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, StringConstraints
from starlette.types import Receive, Scope, Send

from assistant import ratings
from assistant.ask import cited, clean
from assistant.followup import is_complete
from assistant.libraries import Libraries, add_arguments, open_libraries

PORT = 8100


class Exchange(BaseModel):
    question: Annotated[str, StringConstraints(max_length=20_000), AfterValidator(clean)]
    answer: Annotated[str, StringConstraints(max_length=20_000)]


class Ask(BaseModel):
    # Long texts are shortened. The limit only keeps out whole files.
    question: Annotated[
        str,
        StringConstraints(max_length=20_000),
        AfterValidator(clean),
        StringConstraints(min_length=1),
    ]
    # What a follow-up question can point back to. The server itself remembers nothing.
    previous: Exchange | None = None


class EventStream(StreamingResponse):
    """Sends events as JSON lines while a thread produces them.

    When the reader leaves, `stopped` is set and the thread ends at its next event.
    Without it, an abandoned answer would keep everyone else waiting.
    """

    def __init__(self, events: Iterator[dict], stopped: threading.Event):
        self._events, self._stopped = events, stopped
        super().__init__(self._lines(), media_type="application/x-ndjson")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._stopped.set()

    async def _lines(self) -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict | None] = asyncio.Queue()

        def produce() -> None:
            for event in self._events:
                loop.call_soon_threadsafe(queue.put_nowait, event)
            loop.call_soon_threadsafe(queue.put_nowait, None)

        threading.Thread(target=produce, daemon=True).start()
        while (event := await queue.get()) is not None:
            yield json.dumps(event, ensure_ascii=False) + "\n"


class Laps:
    """The seconds that each step of an answer took, for the log."""

    def __init__(self):
        self._start = self._last = time.perf_counter()
        self._seconds: dict[str, float] = {}

    def end(self, step: str) -> None:
        now = time.perf_counter()
        # A step runs twice when the first library finds nothing.
        self._seconds[step] = self._seconds.get(step, 0) + now - self._last
        self._last = now

    def __str__(self) -> str:
        steps = ", ".join(f"{step} {seconds:.1f}" for step, seconds in self._seconds.items())
        return f"{self._last - self._start:.1f} s ({steps})"


def create_app(
    libraries: Libraries,
    kiwix: str,
    web: Path | None = None,
    ratings_file: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="Offline assistant")
    # The CPU can only write one answer at a time. The others wait for their turn.
    turn = threading.Lock()

    loading = threading.Lock()

    def warm_up_model(answered: str | None = None) -> None:
        # Pages can open at the same time, and a running answer already has the model.
        if turn.locked() or not loading.acquire(blocking=False):
            return
        try:
            libraries.warm_up(turn.locked, answered)
        except OSError as error:
            print(f"Couldn't prepare the language model: {error}", file=sys.stderr, flush=True)
        finally:
            loading.release()

    def events(
        question: str, previous: Exchange | None, stopped: threading.Event
    ) -> Iterator[dict]:
        if turn.locked():
            yield {"type": "waiting"}
        laps = Laps()
        with turn:
            laps.end("wait")
            if stopped.is_set():
                return
            try:
                if previous and not is_complete(question):
                    yield {"type": "understanding"}
                    asked = question
                    question = libraries.complete(asked, previous.question, previous.answer)
                    laps.end("understand")
                    if stopped.is_set():
                        return
                    if question != asked:
                        yield {"type": "understood", "question": question}
                for library in libraries.for_question(question):
                    yield {"type": "rephrasing"}
                    query = library.rephrase(question)
                    laps.end("rephrase")
                    if stopped.is_set():
                        return
                    yield {
                        "type": "searching",
                        "query": query,
                        "library": library.name,
                        "size": library.size,
                    }
                    sources = library.find(question, query)
                    laps.end("search")
                    if stopped.is_set():
                        return
                    if sources:
                        break
                yield {
                    "type": "sources",
                    "sources": [
                        {
                            "title": source.page.title,
                            "url": source.page.url(kiwix, library.book),
                            "passages": source.texts,
                        }
                        for source in sources
                    ],
                }
                answer = ""
                for text in library.answer(question, query, sources) if sources else ():
                    if stopped.is_set():
                        return  # closes the connection to Ollama, which stops writing
                    if not answer:
                        laps.end("read")
                    answer += text
                    yield {"type": "text", "text": text}
                laps.end("write")
                # Without the question, which is nobody else's business.
                result = f"Answered from {library.name}" if sources else "Found nothing"
                print(f"{result} in {laps}", flush=True)
                yield {"type": "done", "cited": sorted(cited(answer))}
            except OSError as error:
                yield {"type": "error", "message": f"The language model isn't available: {error}"}
                return
        # While the answer is being read. Not here, so that the page sees that it's complete.
        threading.Thread(target=warm_up_model, args=(question,), daemon=True).start()

    @app.post("/api/ask")
    async def ask(body: Ask) -> EventStream:
        """One JSON object per line, sent as soon as each part is ready."""
        stopped = threading.Event()
        return EventStream(events(body.question, body.previous, stopped), stopped)

    @app.post("/api/warm-up", status_code=202)
    def warm_up(tasks: BackgroundTasks) -> None:
        """Called when the page opens, so the model is ready by the time of the question."""
        tasks.add_task(warm_up_model)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if ratings_file:
        app.include_router(ratings.router(ratings_file))
    if web:
        app.mount("/", StaticFiles(directory=web, html=True))
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the web page.")
    add_arguments(parser)
    parser.add_argument("--web", type=Path, help="folder with the built web page")
    parser.add_argument(
        "--ratings", type=Path, help="file for the ratings (default: ratings.jsonl in --data)"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()

    app = create_app(
        open_libraries(args), args.kiwix, args.web, args.ratings or args.data / "ratings.jsonl"
    )
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
