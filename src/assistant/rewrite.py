"""Turn a question into a short English search query, using the local language model.

The library is almost entirely in English. A French or Arabic question shares few
words with it, and everyday wording ("trackpad", "won't charge") often differs
from the words in a guide's title.
"""

import json
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
MODEL = "qwen3.5:2b-q4_K_M"
MAX_TOKENS = 40
TIMEOUT = 90  # the first question also waits for the model to load

# A small model copies the examples more than it follows the rules. None of their
# devices is in the test questions.
PROMPT = """\
Turn the question into a short English search query for a repair library: \
brand, model, then the part or topic. \
Keep names and model numbers exactly as written. Add nothing else.

Mon iPhone 7 ne charge plus => iPhone 7 charging port replacement
my surface pro 4 trackpad is dead => Surface Pro 4 touchpad replacement
people can't hear me on my pixel 5 => Pixel 5 microphone replacement
شاشة هاتف هواوي P30 مكسورة => Huawei P30 screen replacement
Qu'est-ce que la Canon AE-1 ? => Canon AE-1"""


def rewrite(question: str, ollama: str = OLLAMA, model: str = MODEL) -> str:
    """Raises OSError when Ollama can't be reached or doesn't have the model."""
    body = {
        "model": model,
        "stream": False,
        "think": False,  # reasoning first would take minutes on this CPU
        "options": {"temperature": 0, "num_predict": MAX_TOKENS},
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"{question} =>"},
        ],
    }
    request = urllib.request.Request(
        f"{ollama}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        answer = json.load(response)["message"]["content"]
    # It sometimes repeats the question and the arrow before its answer.
    return " ".join(answer.split("=>")[-1].split()) or question
