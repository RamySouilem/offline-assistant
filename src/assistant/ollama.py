"""Talk to the language model in Ollama, which runs on the same machine."""

import json
import urllib.request
from collections.abc import Iterator

URL = "http://127.0.0.1:11434"
MODEL = "qwen3.5:2b-q4_K_M"
TIMEOUT = 120  # the first request also waits for the model to load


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
    request = urllib.request.Request(
        f"{url}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        for line in response:
            part = json.loads(line)
            if "error" in part:
                raise OSError(f"Ollama stopped: {part['error']}")
            yield part["message"]["content"]
