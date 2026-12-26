"""Talk to the language model in Ollama, which runs on the same machine."""

import json
import urllib.request
from collections.abc import Iterator

URL = "http://127.0.0.1:11434"
MODEL = "qwen3.5:2b-q4_K_M"
TIMEOUT = 120  # the first request also waits for the model to load


def load(url: str = URL) -> None:
    """Load the model into memory, which happens when there is nothing to write.

    Ollama unloads it again after a few minutes without questions.
    """
    with urllib.request.urlopen(_post(url, {"model": MODEL, "messages": []}), timeout=TIMEOUT):
        pass


def _post(url: str, body: dict) -> urllib.request.Request:
    return urllib.request.Request(
        f"{url}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )


def chat(system: str, user: str, max_tokens: int, url: str = URL) -> Iterator[str]:
    """Yield the answer piece by piece, as the model writes it.

    Raises OSError when Ollama can't be reached or doesn't have the model.
    """
    body = {
        "model": MODEL,
        "think": False,  # reasoning first would take minutes on this CPU
        "options": {"temperature": 0, "num_predict": max_tokens},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    with urllib.request.urlopen(_post(url, body), timeout=TIMEOUT) as response:
        for line in response:
            part = json.loads(line)
            if "error" in part:
                raise OSError(f"Ollama stopped: {part['error']}")
            yield part["message"]["content"]
