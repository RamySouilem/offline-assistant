"""Measure how often the search finds the right page.

    python -m assistant.evaluate questions/ifixit.jsonl --data /mnt/data/rag
    python -m assistant.evaluate questions/wikipedia.jsonl --data /mnt/data/rag --wikipedia FILE

Each line of the file is a question with the paths of the pages that answer it.
Tune the search on the "tune" questions only. The "test" questions are for
checking the final choice, so they must not influence it.
"""

import argparse
import json
import time
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from assistant import ollama
from assistant.ask import SOURCES
from assistant.embed import Embedder
from assistant.encyclopedia import Encyclopedia
from assistant.intros import open_intros
from assistant.rewrite import rewrite
from assistant.search import CANDIDATES, LIBRARY, Passage, all_searches, merge, open_library

# The answer step can only give the model a few passages, so lower places don't help.
TOP = 5


@dataclass(frozen=True)
class Question:
    text: str
    language: str
    split: str
    paths: frozenset[str]  # empty when the library has no answer


def read_questions(file: Path, split: str) -> list[Question]:
    questions = []
    for line in file.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["split"] == split:
            questions.append(
                Question(row["question"], row["language"], split, frozenset(row["paths"]))
            )
    return questions


def place(results: Sequence[Passage], paths: Collection[str]) -> int | None:
    """Position of the first passage from a right page, counted from 1."""
    return next((i for i, passage in enumerate(results, 1) if passage.path in paths), None)


def summary(places: Sequence[int | None]) -> str:
    found = sum(p is not None and p <= TOP for p in places)
    first = sum(p == 1 for p in places)
    mrr = sum(1 / p for p in places if p) / len(places)
    return f"top {TOP}: {found}/{len(places)}  first: {first}/{len(places)}  MRR: {mrr:.2f}"


def measure_wikipedia(library: Encyclopedia, questions: Sequence[Question]) -> None:
    """Only the first three articles are read for an answer, so those are what counts."""
    places = []
    seconds = 0.0
    for question in questions:
        query = library.rephrase(question.text)
        start = time.perf_counter()
        articles = [passages[0] for passages in library.search(question.text, query)]
        seconds += time.perf_counter() - start
        places.append(place(articles[:SOURCES], question.paths))
        if places[-1] is None:
            print(f"Missed: {question.text}\n  searched for: {query}")
            print(f"  got: {', '.join(article.path for article in articles[:SOURCES])}")
    print()
    for language in ["all", *sorted({q.language for q in questions})]:
        ranks = [
            rank
            for rank, question in zip(places, questions, strict=True)
            if language in ("all", question.language)
        ]
        found, first = sum(rank is not None for rank in ranks), ranks.count(1)
        print(f"{language:4} top {SOURCES}: {found}/{len(ranks)}  first: {first}/{len(ranks)}")
    print(f"\n{seconds / len(questions):.1f} s per search, without rewriting the question")


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the search on a set of questions.")
    parser.add_argument("questions", type=Path)
    parser.add_argument("--data", type=Path, required=True, help="folder with the index and model")
    parser.add_argument("--library", default=LIBRARY)
    parser.add_argument("--wikipedia", type=Path, help="search this ZIM file instead")
    parser.add_argument("--ollama", default=ollama.URL)
    parser.add_argument("--split", choices=["tune", "test"], default="tune")
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()

    # Questions without an answer test the answer step, not the search.
    questions = [q for q in read_questions(args.questions, args.split) if q.paths]
    if not questions:
        parser.error(f"no {args.split} questions in {args.questions}")
    embedder = Embedder(args.data / "models", args.threads)
    if args.wikipedia:
        measure_wikipedia(
            Encyclopedia(args.wikipedia, embedder, args.ollama, open_intros(args.data)), questions
        )
        return
    table = open_library(args.data, args.library)

    places: dict[str, list[int | None]] = defaultdict(list)
    for question in questions:
        # Fails without Ollama: scores without the rewriting would be misleading.
        query = rewrite(question.text, args.ollama)
        rankings = all_searches(table, embedder, question.text, query)
        rankings.setdefault("question", rankings["vectors"])
        rankings["merged"] = merge(list(rankings.values()), CANDIDATES)
        for method, results in rankings.items():
            places[method].append(place(results, question.paths))
        if (places["merged"][-1] or TOP + 1) > TOP:
            found = ", ".join(f"{method} {ranks[-1] or '-'}" for method, ranks in places.items())
            print(f"Missed ({found}): {question.text}")
            print(f"  searched for: {query}")
            print(f"  wanted: {min(question.paths)}")
            for passage in rankings["merged"][:TOP]:
                print(f"  got: {passage.path}")

    for language in ["all", *sorted({q.language for q in questions})]:
        print(f"\n{language}")
        for method, ranks in places.items():
            chosen = [
                rank
                for rank, question in zip(ranks, questions, strict=True)
                if language in ("all", question.language)
            ]
            print(f"  {method:9} {summary(chosen)}")


if __name__ == "__main__":
    main()
