"""Turn a question into a short English search query, using the local language model.

The library is almost entirely in English. A French or Arabic question shares few
words with it, and everyday wording ("trackpad", "won't charge") often differs
from the words in a guide's title.
"""

import re

from assistant import ollama

MAX_TOKENS = 40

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
Qu'est-ce que la Canon AE-1 ? => Canon AE-1
Quelle pile pour une montre Casio F-91W ? => Casio F-91W battery type
ما هي سعة ثلاجة سامسونج RT38؟ => Samsung RT38 capacity"""


def read_ahead(url: str = ollama.URL) -> None:
    """Let the model read the instructions before there is a question."""
    ollama.read_ahead(PROMPT, url)


def rewrite(question: str, url: str = ollama.URL) -> str:
    """Raises OSError when Ollama can't be reached or doesn't have the model."""
    answer = "".join(ollama.chat(PROMPT, f"{question} =>", MAX_TOKENS, url))
    # It sometimes repeats the question and the arrow before its answer.
    query = " ".join(answer.split("=>")[-1].split())
    return _restore_names(question, query) if query else question


def _restore_names(question: str, query: str) -> str:
    """Add the names and model numbers that the model dropped or changed ("S2" to "S20")."""
    words = re.findall(r"[^\W_]+(?:-[^\W_]+)*", question)
    names = [
        word
        for position, word in enumerate(words)
        if re.search(r"\d", word) or (position > 0 and len(word) > 1 and word[0].isupper())
    ]
    kept = {word.lower() for word in re.findall(r"[^\W_]+(?:-[^\W_]+)*", query)}
    return " ".join([query, *(name for name in names if name.lower() not in kept)])
