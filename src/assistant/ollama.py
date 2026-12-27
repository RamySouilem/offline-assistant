"""Talk to the language model in Ollama, which runs on the same machine."""

import json
import urllib.request
from collections.abc import Iterator, Sequence

URL = "http://127.0.0.1:11434"
MODEL = "qwen3.5:2b-q4_K_M"
TIMEOUT = 120  # the first request also waits for the model to load


def load(url: str = URL) -> None:
    """Load the model into memory, which happens when there is nothing to write.

    Ollama unloads it again after a few minutes without questions.
    """
    with urllib.request.urlopen(_post(url, {"model": MODEL, "messages": []}), timeout=TIMEOUT):
        pass


def read_ahead(system: str, url: str = URL, turns: Sequence[tuple[str, str]] = ()) -> None:
    """Let the model read the part of a prompt that is always the same.

    Ollama keeps what it has read. The next `chat` with the same `system` and `turns` then
    only reads the question, but only if an earlier prompt ended right where the question
    starts. That's why this writes out the format of the model's conversations by hand. If
    another model has another format, nothing breaks, but nothing gets faster either.
    """
    messages = [("system", system), *turns]
    prompt = "".join(f"<|im_start|>{role}\n{text}<|im_end|>\n" for role, text in messages)
    body = {
        "model": MODEL,
        "raw": True,
        "stream": False,
        "prompt": f"{prompt}<|im_start|>user\n",
        "options": {"num_predict": 1},
    }
    with urllib.request.urlopen(_post(url, body, "generate"), timeout=TIMEOUT):
        pass


def _post(url: str, body: dict, action: str = "chat") -> urllib.request.Request:
    return urllib.request.Request(
        f"{url}/api/{action}", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )


def chat(
    system: str,
    user: str,
    max_tokens: int,
    url: str = URL,
    turns: Sequence[tuple[str, str]] = (),
) -> Iterator[str]:
    """Yield the answer piece by piece, as the model writes it.

    `turns` are earlier messages, as pairs of the role ("user" or "assistant") and the text.

    Raises OSError when Ollama can't be reached or doesn't have the model.
    """
    body = {
        "model": MODEL,
        "think": False,  # reasoning first would take minutes on this CPU
        "options": {"temperature": 0, "num_predict": max_tokens},
        "messages": [
            {"role": "system", "content": system},
            *({"role": role, "content": text} for role, text in turns),
            {"role": "user", "content": user},
        ],
    }
    with urllib.request.urlopen(_post(url, body), timeout=TIMEOUT) as response:
        for line in response:
            part = json.loads(line)
            if "error" in part:
                raise OSError(f"Ollama stopped: {part['error']}")
            yield part["message"]["content"]
