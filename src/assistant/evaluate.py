"""Measure how often the search finds the right page.

    python -m assistant.evaluate questions/ifixit.jsonl --data /mnt/data/rag

Each line of the file is a question with the paths of the pages that answer it.
Tune the search on the "tune" questions only. The "test" questions are for
checking the final choice, so they must not influence it.
"""

import argparse
import json
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from assistant import ollama
from assistant.embed import Embedder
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the search on a set of questions.")
    parser.add_argument("questions", type=Path)
    parser.add_argument("--data", type=Path, required=True, help="folder with the index and model")
    parser.add_argument("--library", default=LIBRARY)
    parser.add_argument("--ollama", default=ollama.URL)
    parser.add_argument("--split", choices=["tune", "test"], default="tune")
    parser.add_argument("--threads", type=int, default=2, help="CPU threads")
    args = parser.parse_args()

    # Questions without an answer test the answer step, not the search.
    questions = [q for q in read_questions(args.questions, args.split) if q.paths]
    if not questions:
        parser.error(f"no {args.split} questions in {args.questions}")
    table = open_library(args.data, args.library)
    embedder = Embedder(args.data / "models", args.threads)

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
