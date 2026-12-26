"""Turn a Wikipedia article from the offline library into plain text sections.

Left out: tables other than the infobox, references, link lists and notes to readers.
"""

import re
from collections.abc import Iterator

from selectolax.lexbor import LexborHTMLParser, LexborNode

from assistant.chunk import Section
from assistant.ifixit import Page, sentences, text

INTRODUCTION = "Introduction"
FACTS = "Key facts"
_HEADINGS = ("h2", "h3", "h4")
_LEFT_OUT = """
    style, script, figure, math annotation, table:not(.infobox), .reference, .reflist, .refbegin,
    .navbox, .hatnote, .metadata, .noprint, .mw-editsection, .mw-empty-elt, .shortdescription,
    .sistersitebox, .side-box, .gallery, .ext-phonos, .mw-ref, .IPA, .listening-tag
"""
# These hold links, not text. "Notes" are the footnotes.
_LINK_SECTIONS = {
    "bibliography",
    "citations",
    "external links",
    "further reading",
    "notes",
    "references",
    "see also",
    "sources",
}


def parse_article(html: str | bytes) -> Page | None:
    """Return the article's text, or None if the page isn't an article with text."""
    tree = LexborHTMLParser(html)
    title, body = tree.css_first("h1, title"), tree.css_first("#mw-content-text, .mw-parser-output")
    if title is None or body is None:
        return None
    for node in body.css(_LEFT_OUT):
        node.decompose()
    for power in body.css("sup"):
        if re.fullmatch(r"[−-]?\d+", exponent := text(power)):
            power.replace_with(f"^{exponent}")
    found = [section for section in _sections(body) if section.text]
    return Page(text(title), "article", found) if found else None


def _sections(body: LexborNode) -> Iterator[Section]:
    # The infobox comes first on the page, but the introduction says what the article is about.
    facts = [_fact(row) for row in body.css(".infobox tr")]
    for box in body.css(".infobox"):
        box.decompose()

    heading, lines = INTRODUCTION, []
    # The heading of each level above the current one: "History, Middle Ages".
    above: dict[str, str] = {}
    skipped = False
    for node in body.css(", ".join((*_HEADINGS, "p", "li", "dd", "blockquote"))):
        if node.tag in _HEADINGS:
            if not skipped:
                yield Section(heading, " ".join(lines))
            if heading == INTRODUCTION:
                yield Section(FACTS, " ".join(fact for fact in facts if fact))
            above = {tag: name for tag, name in above.items() if tag < node.tag}
            above[node.tag] = text(node)
            heading, lines = ", ".join(above.values()), []
            skipped = above.get("h2", "").lower() in _LINK_SECTIONS
        elif not skipped and not _nested(node):
            lines += sentences([node])
    if not skipped:
        yield Section(heading, " ".join(lines))
    if heading == INTRODUCTION:
        yield Section(FACTS, " ".join(fact for fact in facts if fact))


def _fact(row: LexborNode) -> str:
    label, value = row.css_first("th"), row.css_first("td")
    if not label or not value or not text(label) or not text(value):
        return ""
    return f"{text(label)}: {text(value)}."


def _nested(node: LexborNode) -> bool:
    """Inside another block, whose text already includes this one."""
    parent = node.parent
    while parent is not None and parent.tag != "section":
        if parent.tag in ("li", "dd", "blockquote", "td"):
            return True
        parent = parent.parent
    return False
