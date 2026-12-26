import io
import json

import pytest

from assistant import rewrite


@pytest.fixture
def model(monkeypatch):
    """Answers with a fixed text and keeps the request it got."""
    sent = {}

    def install(answer):
        def urlopen(request, timeout):
            sent.update(json.loads(request.data), url=request.full_url)
            return io.BytesIO(json.dumps({"message": {"content": answer}}).encode())

        monkeypatch.setattr(rewrite.urllib.request, "urlopen", urlopen)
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
