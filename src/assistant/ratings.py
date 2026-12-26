"""Store the ratings given on the page, and turn them into test questions.

    python -m assistant.ratings ratings.jsonl > my-questions.jsonl

A good rating becomes a line that assistant.evaluate can read, with the cited pages as
the right ones. A bad rating doesn't say which page would have been right, so those
answers are listed on stderr, to be looked up and added by hand.
"""

import argparse
import json
import sys
import threading
import zlib
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import unquote, urlsplit

from fastapi import APIRouter
from fastapi import Path as InPath
from pydantic import BaseModel, Field

from assistant.language import detect
from assistant.search import LIBRARY

CODES = {"French": "fr", "Arabic": "ar", None: "en"}


class RatedSource(BaseModel):
    title: str = Field(max_length=1_000)
    url: str = Field(max_length=5_000)


class Rating(BaseModel):
    """The whole answer comes along, because the server doesn't remember what it wrote."""

    rating: Literal["good", "bad"] | None  # None takes a rating back
    question: str = Field(min_length=1, max_length=20_000)
    query: str = Field(max_length=5_000)
    answer: str = Field(max_length=20_000)
    sources: list[RatedSource] = Field(max_length=20)
    cited: list[int] = Field(max_length=20)


def router(file: Path) -> APIRouter:
    routes = APIRouter()
    writing = threading.Lock()

    @routes.put("/api/ratings/{answer_id}", status_code=204)
    def rate(answer_id: Annotated[str, InPath(pattern="^[0-9a-f]{32}$")], body: Rating) -> None:
        """Only adds lines. The last one about an answer counts."""
        row = {"id": answer_id, "time": datetime.now(UTC).isoformat(timespec="seconds")}
        line = json.dumps(row | body.model_dump(), ensure_ascii=False)
        with writing, file.open("a", encoding="utf-8") as lines:
            lines.write(line + "\n")

    return routes


def read_ratings(file: Path) -> list[dict]:
    """The ratings that still stand, one per question."""
    answers: dict[str, dict] = {}
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
        except ValueError:
            # A power cut can leave half a line.
            print(f"Skipped line {number}, which is damaged.", file=sys.stderr)
            continue
        answers.pop(row["id"], None)  # so that the newest is last
        answers[row["id"]] = row
    questions: dict[str, dict] = {}
    for row in answers.values():
        if row["rating"]:
            questions[row["question"]] = row
    return list(questions.values())


def pages(urls: Iterable[str], library: str) -> list[str]:
    """The paths in the library that these Kiwix links lead to."""
    start = f"/content/{library}/"
    paths = (urlsplit(url).path for url in urls)
    return [unquote(path.removeprefix(start)) for path in paths if path.startswith(start)]


def as_question(row: dict, library: str) -> dict | None:
    """The rating as a line for assistant.evaluate, or None if the right page isn't known."""
    urls = [source["url"] for source in row["sources"]]
    used = [urls[number - 1] for number in row["cited"] if 0 < number <= len(urls)]
    paths = pages(used, library)
    # Without sources, a good rating means that finding nothing was right.
    if row["rating"] != "good" or (urls and not paths):
        return None
    question = row["question"]
    # Decided by the text, so a question never moves between tuning and testing.
    split = "test" if zlib.crc32(question.encode()) % 2 else "tune"
    language = CODES[detect(question)]
    return {"question": question, "language": language, "split": split, "paths": paths}


def describe(row: dict) -> str:
    found = [
        f"  {'*' if number in row['cited'] else ' '} {source['title']}  {source['url']}"
        for number, source in enumerate(row["sources"], 1)
    ]
    return "\n".join(
        [
            f"[{row['rating']}] {row['question']}",
            f"  searched for: {row['query']}",
            f"  answer: {row['answer'] or '(nothing found)'}",
            *found,
        ]
    )


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Turn ratings into test questions.")
    parser.add_argument("ratings", type=Path)
    parser.add_argument("--library", default=LIBRARY)
    args = parser.parse_args(arguments)
    if not args.ratings.exists():
        parser.error(f"{args.ratings} doesn't exist. It's created by the first rating.")

    unclear = []
    for row in read_ratings(args.ratings):
        if question := as_question(row, args.library):
            print(json.dumps(question, ensure_ascii=False))
        else:
            unclear.append(row)
    if unclear:
        print("\nThe right page isn't known for these (* = cited):", file=sys.stderr)
    for row in unclear:
        print(f"\n{describe(row)}", file=sys.stderr)


if __name__ == "__main__":
    main()
