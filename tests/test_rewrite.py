import io
import json

import pytest

from assistant import ollama, rewrite


@pytest.fixture
def model(monkeypatch):
    """Answers with a fixed text and keeps the request it got."""
    sent = {}

    def install(answer):
        def urlopen(request, timeout):
            sent.update(json.loads(request.data), url=request.full_url)
            half = len(answer) // 2  # Ollama sends the answer in pieces, one per line
            parts = [{"message": {"content": text}} for text in (answer[:half], answer[half:])]
            return io.BytesIO("\n".join(json.dumps(part) for part in parts).encode())

        monkeypatch.setattr(ollama.urllib.request, "urlopen", urlopen)
        return sent

    return install


def test_asks_the_model_without_reasoning(model):
    sent = model("Pixel 2 motherboard")
    assert rewrite.rewrite("كيف أغير اللوحة؟", "http://ollama") == "Pixel 2 motherboard"
    assert sent["url"] == "http://ollama/api/chat"
    assert sent["think"] is False
    assert sent["messages"][-1]["content"] == "كيف أغير اللوحة؟ =>"


def test_keeps_only_what_follows_the_last_arrow(model):
    model("my fan is loud =>\n laptop fan\nreplacement ")
    assert rewrite.rewrite("my fan is loud") == "laptop fan replacement"


def test_an_empty_answer_falls_back_to_the_question(model):
    model(" ")
    assert rewrite.rewrite("my fan is loud") == "my fan is loud"


def test_an_error_halfway_is_raised(monkeypatch):
    lines = b'{"message": {"content": "Laptop"}}\n{"error": "out of memory"}\n'
    monkeypatch.setattr(ollama.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(lines))
    with pytest.raises(OSError, match="out of memory"):
        rewrite.rewrite("my fan is loud")


@pytest.mark.parametrize(
    ("question", "answer", "query"),
    [
        ("galaxy s2 won't charge", "Samsung Galaxy S20 port", "Samsung Galaxy S20 port s2"),
        ("Quel tournevis pour le Dell Vostro 3750 ?", "flat head", "flat head Dell Vostro 3750"),
        ("Mon Casio F-91W est lent", "casio f-91w slow", "casio f-91w slow"),
        ("How do I open it", "opening", "opening"),
    ],
)
def test_names_the_model_dropped_are_added_back(model, question, answer, query):
    model(answer)
    assert rewrite.rewrite(question) == query


def test_reads_ahead_up_to_where_the_question_starts(model):
    sent = model("")
    rewrite.read_ahead("http://ollama")
    assert sent["url"] == "http://ollama/api/generate"
    start, end = f"system\n{rewrite.PROMPT}<|im_end|>", "<|im_start|>user\n"
    assert sent["prompt"] == f"<|im_start|>{start}\n{end}"
