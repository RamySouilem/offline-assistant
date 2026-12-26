import json
import re
import threading
import time
from queue import Queue

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from assistant.ask import Source
from assistant.search import Passage
from assistant.server import create_app


class FakeLibrary:
    name, book, size = "iFixit", "ifixit", "7 passages"

    def __init__(self):
        self.sources = [Source(Passage("Guide/A+B/1", "Fan", "Steps", "", 0), ["text"])]
        self.error = None
        self.asked = []

    def rephrase(self, question):
        if self.error:
            raise self.error
        self.asked.append(question)
        return f"query for {question}"

    def find(self, question, query):
        return self.sources

    def answer(self, question, query, sources):
        yield "Replace "
        yield "it [1]."


class Libraries:
    def __init__(self, *libraries):
        self.libraries = libraries
        self.loaded, self.error = 0, None
        self.answered = Queue()

    def for_question(self, question):
        return self.libraries

    def complete(self, question, before, answer):
        return question if question == "why?" else f"{question} {before} {answer}"

    def warm_up(self, is_busy, answered):
        assert not is_busy()
        self.answered.put(answered)
        self.loaded += 1
        if self.error:
            raise self.error


@pytest.fixture
def assistant():
    return FakeLibrary()


@pytest.fixture
def ask(assistant):
    client = TestClient(create_app(Libraries(assistant), "http://kiwix"))

    def ask(question):
        response = client.post("/api/ask", json={"question": question})
        response.raise_for_status()
        return [json.loads(line) for line in response.text.splitlines()]

    return ask


def test_streams_the_sources_before_the_answer(ask):
    assert ask("my fan is loud") == [
        {"type": "rephrasing"},
        {
            "type": "searching",
            "query": "query for my fan is loud",
            "library": "iFixit",
            "size": "7 passages",
        },
        {
            "type": "sources",
            "sources": [
                {
                    "title": "Fan",
                    "url": "http://kiwix/content/ifixit/Guide/A%2BB/1",
                    "passages": ["text"],
                }
            ],
        },
        {"type": "text", "text": "Replace "},
        {"type": "text", "text": "it [1]."},
        {"type": "done", "cited": [1]},
    ]


def ask_after(assistant, question):
    client = TestClient(create_app(Libraries(assistant), "http://kiwix"))
    body = {"question": question, "previous": {"question": "LG  G5?", "answer": "Pull."}}
    response = client.post("/api/ask", json=body)
    return [json.loads(line) for line in response.text.splitlines()]


def test_a_follow_up_question_is_written_out_first(assistant):
    events = ask_after(assistant, "and then?")
    assert events[:2] == [
        {"type": "understanding"},
        {"type": "understood", "question": "and then? LG G5? Pull."},
    ]
    assert assistant.asked == ["and then? LG G5? Pull."]


def test_a_question_that_stays_the_same_is_not_repeated(assistant):
    assert [event["type"] for event in ask_after(assistant, "why?")][:2] == [
        "understanding",
        "rephrasing",
    ]
    clear = ask_after(assistant, "how do I open a MacBook Air 2015")
    assert clear[0]["type"] == "rephrasing"


def test_logs_the_time_of_each_step_but_not_the_question(ask, capsys):
    ask("my secret question")
    log = capsys.readouterr().out
    assert re.search(r"Answered from iFixit in [\d.]+ s \(wait 0.0, .*search .*read .*write", log)
    assert "secret" not in log


def test_no_sources_means_no_answer(ask, assistant):
    assistant.sources = []
    assert ask("boil an egg")[2:] == [
        {"type": "sources", "sources": []},
        {"type": "done", "cited": []},
    ]


def test_tries_the_second_library_when_the_first_finds_nothing(assistant):
    assistant.sources = []
    second = FakeLibrary()
    second.name, second.book = "Wikipedia", "wikipedia"
    client = TestClient(create_app(Libraries(assistant, second), "http://kiwix"))
    response = client.post("/api/ask", json={"question": "Galaxy"})
    events = [json.loads(line) for line in response.text.splitlines()]
    searched = [event["library"] for event in events if event["type"] == "searching"]
    assert searched == ["iFixit", "Wikipedia"]
    [found] = [event["sources"] for event in events if event["type"] == "sources"]
    assert found[0]["url"].startswith("http://kiwix/content/wikipedia/")
    assert events[-1]["type"] == "done"


def test_loads_the_model_when_the_page_opens(assistant, capsys):
    libraries = Libraries(assistant)
    client = TestClient(create_app(libraries, "http://kiwix"))
    assert client.post("/api/warm-up").status_code == 202
    libraries.error = ConnectionRefusedError("connection refused")
    assert client.post("/api/warm-up").status_code == 202
    assert libraries.loaded == 2
    assert "connection refused" in capsys.readouterr().err


def test_prepares_for_a_follow_up_after_each_answer(assistant):
    libraries = Libraries(assistant)
    client = TestClient(create_app(libraries, "http://kiwix"))
    client.post("/api/ask", json={"question": "Où est la pile ?"})
    assert libraries.answered.get(timeout=5) == "Où est la pile ?"


def test_reports_that_ollama_is_down_and_takes_the_next_question(ask, assistant):
    assistant.error = ConnectionRefusedError("connection refused")
    assert ask("one")[-1]["type"] == "error"
    assistant.error = None
    assert ask("two")[-1]["type"] == "done"


def test_a_second_question_waits_for_the_first(ask, assistant):
    started, finish = threading.Event(), threading.Event()
    rephrase = assistant.rephrase

    def slow_rephrase(question):
        if question == "first":
            started.set()
            assert finish.wait(5)
        return rephrase(question)

    assistant.rephrase = slow_rephrase
    answers = {}
    first = threading.Thread(target=lambda: answers.update(first=ask("first")))
    first.start()
    assert started.wait(5)
    second = threading.Thread(target=lambda: answers.update(second=ask("second")))
    second.start()
    second.join(0.3)
    assert second.is_alive()
    finish.set()
    first.join(5)
    second.join(5)
    assert answers["first"][0] == {"type": "rephrasing"}
    assert answers["second"][0] == {"type": "waiting"}
    assert answers["second"][-1]["type"] == "done"


@pytest.mark.parametrize("question", ["", "   ", "\u200f", "x" * 20_001])
def test_refuses_empty_questions_and_whole_files(assistant, question):
    client = TestClient(create_app(Libraries(assistant), "http://kiwix"))
    assert client.post("/api/ask", json={"question": question}).status_code == 422


def test_accepts_messy_questions(ask, assistant):
    ask("  Galaxy\n\tS٢٣ ")
    ask("word " * 300)
    assert assistant.asked[0] == "Galaxy S23"
    assert 490 < len(assistant.asked[1]) <= 500


def test_serves_the_page_next_to_the_api(assistant, tmp_path):
    (tmp_path / "index.html").write_text("<h1>Ask</h1>")
    client = TestClient(create_app(Libraries(assistant), "http://kiwix", tmp_path))
    assert client.get("/").text == "<h1>Ask</h1>"
    assert client.get("/api/health").json() == {"status": "ok"}


def test_saves_ratings_next_to_the_page(assistant, tmp_path):
    (tmp_path / "index.html").write_text("<h1>Ask</h1>")
    file = tmp_path / "ratings.jsonl"
    client = TestClient(create_app(assistant, "http://kiwix", tmp_path, file))
    body = {
        "rating": "good",
        "question": "q",
        "query": "",
        "answer": "",
        "sources": [],
        "cited": [],
    }
    assert client.put(f"/api/ratings/{'a' * 32}", json=body).status_code == 204
    assert json.loads(file.read_text())["question"] == "q"


def test_leaving_halfway_makes_room_for_the_next_question(assistant):
    left = threading.Event()

    def endless(question, query, sources):
        while question == "first" and not left.wait(0.01):
            yield "word "
        # Still busy for a moment after the reader left.
        yield "last"

    assistant.answer = endless
    config = uvicorn.Config(
        create_app(Libraries(assistant), "http://kiwix"), port=0, log_level="error"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
        with client.stream("POST", "/api/ask", json={"question": "first"}) as response:
            for line in response.iter_lines():
                if "word" in line:
                    break
        # "first" never ends by itself: only the reader leaving can free the turn.
        assert '"done"' in client.post("/api/ask", json={"question": "second"}).text
    left.set()
    server.should_exit = True
    thread.join(5)
