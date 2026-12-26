"""Write a follow-up question out in full: "when was he born" after one about Michelangelo.

The searches, the choice of the library and the answer all need a question that makes
sense alone. The language model fills in what "he" stands for, from the question and
answer before it. On a new subject it's told to copy the question.
"""

import re

from assistant import ollama
from assistant.language import detect

MAX_TOKENS = 60
# The end of a long answer rarely says what the question was about.
MAX_ANSWER = 300

PROMPT = """\
Someone asks a follow-up question. Write it out in full, so that it can be understood on its own: \
name the thing, person or device it is about. Keep its language. Never answer it. \
If it is already complete, copy it."""

# Only those in the language of the question are used: the model reads about 45 tokens a
# second on the server, and learns little from the others. As turns of a conversation,
# they work much better than as text in the instructions.
EXAMPLES = {
    None: [
        (
            "who invented the light bulb",
            "Thomas Edison patented the first practical light bulb in 1879.",
            "where was he born",
            "where was Thomas Edison born",
        ),
        (
            "my iPad Air 2 screen is cracked",
            "Follow the iPad Air 2 Screen Replacement guide.",
            "and the speaker?",
            "how do I replace the speaker of an iPad Air 2",
        ),
        (
            "2010 Toyota Corolla brake pads",
            "Follow the 2009-2013 Toyota Corolla Front Brake Pads Replacement guide.",
            "what about the 2006 one",
            "2006 Toyota Corolla brake pads",
        ),
        (
            "what is the fastest animal",
            "The peregrine falcon is the fastest animal.",
            "how do planes fly",
            "how do planes fly",
        ),
    ],
    "French": [
        (
            "Quelle est la population du Maroc ?",
            "Le Maroc compte environ 37 millions d'habitants.",
            "et de l'Espagne ?",
            "Quelle est la population de l'Espagne ?",
        ),
        (
            "Qui a peint la Joconde ?",
            "Léonard de Vinci a peint la Joconde.",
            "C'est un tableau italien ?",
            "La Joconde est un tableau italien ?",
        ),
        (
            "Qui a peint la Joconde ?",
            "Léonard de Vinci a peint la Joconde.",
            "Mon iPhone 7 ne charge plus",
            "Mon iPhone 7 ne charge plus",
        ),
    ],
    "Arabic": [
        (
            "من هو صلاح الدين الأيوبي؟",
            "صلاح الدين الأيوبي قائد أسس الدولة الأيوبية.",
            "أين ولد؟",
            "أين ولد صلاح الدين الأيوبي؟",
        ),
        (
            "ما هي عاصمة المغرب؟",
            "عاصمة المغرب هي الرباط.",
            "كم مساحتها؟",
            "كم مساحة الرباط؟",
        ),
        (
            "ما هي عاصمة المغرب؟",
            "عاصمة المغرب هي الرباط.",
            "كيف تعمل الطائرة؟",
            "كيف تعمل الطائرة؟",
        ),
    ],
}

# Words that stand for something said before.
_POINTERS = frozenset(
    """
    it its he him his she her they them their this that these those there one ones same other
    il ils elle elles lui leur leurs son sa ses ce cet cette ces ça cela y en celui celle ceux
    """.split()
)
# Shorter questions often leave something out: "and in Europe?"
COMPLETE = 6  # words


def is_complete(question: str) -> bool:
    """Whether the question clearly makes sense alone, so the model isn't needed.

    It has a name or model number, nothing that points back, and isn't very short.
    """
    words = re.findall(r"\w+", question)
    if len(words) < COMPLETE or _points_back(question):
        return False
    return any(
        re.search(r"\d", word) or (position > 0 and len(word) > 1 and word[0].isupper())
        for position, word in enumerate(words)
    )


def complete(question: str, before: str, answer: str, url: str = ollama.URL) -> str:
    """The question written out in full. `before` is the question that `answer` belongs to."""
    if is_complete(question):
        return question
    answer = re.sub(r"\s*\[[\d,،\s]+\]", "", answer)[:MAX_ANSWER]
    asked = _conversation(before, answer, question)
    written = (
        "".join(ollama.chat(PROMPT, asked, MAX_TOKENS, url, _examples(question)))
        .strip()
        .split("\n")[0]
    )
    # Much longer means that it answered the question.
    longest = len(question) + len(before) + 60
    if written != question and len(written) <= longest and _keeps(question, written):
        return written
    # Left as it was, although it points back: the searches then need the earlier names.
    return f"{question} ({before})" if _points_back(question) else question


def read_ahead(question: str, url: str = ollama.URL) -> None:
    """Prepare for a follow-up in the language of this question, while its answer is read."""
    ollama.read_ahead(PROMPT, url, _examples(question))


def _examples(question: str) -> list[tuple[str, str]]:
    return [
        turn
        for *asked, full in EXAMPLES[detect(question)]
        for turn in (("user", _conversation(*asked)), ("assistant", full))
    ]


def _points_back(question: str) -> bool:
    words = re.findall(r"\w+", question.lower())
    return words[:1] in (["and"], ["et"]) or not _POINTERS.isdisjoint(words)


def _conversation(before: str, answer: str, question: str) -> str:
    return f"Question: {before}\nAnswer: {answer}\nNext: {question}"


def _keeps(question: str, written: str) -> bool:
    """Whether at least half of the longer words are still there, in some form.

    Otherwise the model answered the question or wrote another one.
    """
    words = [w for w in re.findall(r"\w+", question.lower()) if len(w) > 3 and w not in _POINTERS]
    text = written.lower()
    return sum(w[:4] in text for w in words) >= len(words) / 2
