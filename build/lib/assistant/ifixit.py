"""Turn an iFixit page from the offline library into plain text sections.

Two layouts hold useful text: repair guides (an introduction, tools, steps) and
device pages (a summary and wiki text). User comments, author details and link
lists are left out.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from selectolax.lexbor import LexborHTMLParser, LexborNode

from assistant.chunk import Section

_BLOCKS = {"br", "div", "li", "p", "td", "th", "tr"}


@dataclass(frozen=True)
class Page:
    title: str
    kind: str  # "guide" or "device"
    sections: list[Section]


def parse_page(html: str | bytes) -> Page | None:
    """Return the page's text, or None if it has none worth searching.

    Many device pages are only a name and a picture.
    """
    tree = LexborHTMLParser(html)
    title = tree.css_first("h1")
    if title is None:
        return None
    if tree.css_first("#guide-intro"):
        kind, sections = "guide", _guide_sections(tree)
    elif tree.css_first("#wikiRenderedText"):
        kind, sections = "device", _device_sections(tree)
    else:
        return None
    sections = [section for section in sections if section.text]
    return Page(_text(title), kind, sections) if sections else None


def _guide_sections(tree: LexborHTMLParser) -> list[Section]:
    introduction = _sentences(tree.css(".introduction-container [itemprop=description] > *"))
    for label, selector in (("Tools", ".item-list-tools"), ("Parts", ".item-list-parts")):
        names = [_text(node) for node in tree.css(f"{selector} [itemprop=name]")]
        if names:
            introduction.append(f"{label}: {', '.join(names)}.")
    for item in tree.css(".details-item"):
        label, value = item.css_first(".item-title"), item.css_first(".item-value")
        # Difficulty and time answer real questions; the number of steps doesn't.
        if not label or not value or _text(label) == "Steps" or _text(value) == "No estimate":
            continue
        introduction.append(f"{_text(label)}: {_text(value)}.")

    # All steps form one section. A step is often a single short sentence, and
    # as a passage of its own it would be too little to search or answer from.
    steps = []
    for number, step in enumerate(tree.css("li.js-step"), 1):
        lines = _sentences(step.css(".step-lines li > p"))
        if lines:
            steps.append(f"Step {number}: {' '.join(lines)}")
    steps += _sentences(tree.css(".conclusionText > *"))
    return [Section("Introduction", " ".join(introduction)), Section("Steps", " ".join(steps))]


def _device_sections(tree: LexborHTMLParser) -> list[Section]:
    summary = _sentences(tree.css(".banner-blurb [itemprop=description]"))
    return [Section("Summary", " ".join(summary)), *_wiki_sections(tree)]


def _wiki_sections(tree: LexborHTMLParser) -> Iterator[Section]:
    heading, lines = "Overview", []
    for node in tree.css_first("#wikiRenderedText").css("h2, h3, h4, p, li, tr"):
        if node.tag in ("h2", "h3", "h4"):
            yield Section(heading, " ".join(lines))
            heading, lines = _text(node), []
        elif not _inside(node, ("li", "tr")) and not _is_link_entry(node):
            lines += _sentences([node])
    yield Section(heading, " ".join(lines))


def _is_link_entry(node: LexborNode) -> bool:
    """A list item like "Wikipedia: Jeep Wrangler" that only links to a website."""
    if node.tag != "li":
        return False
    links = node.css("a[href*=external_content]")
    linked = sum(len(_text(link).split()) for link in links)
    return bool(links) and len(_text(node).split()) - linked <= 3


def _inside(node: LexborNode, tags: tuple[str, ...]) -> bool:
    parent = node.parent
    while parent is not None and parent.attributes.get("id") != "wikiRenderedText":
        if parent.tag in tags:
            return True
        parent = parent.parent
    return False


def _sentences(nodes: list[LexborNode]) -> list[str]:
    """Text of each node, ending in punctuation so the splitter sees a sentence."""
    texts = [_text(node) for node in nodes]
    return [text if text[-1] in ".!?:" else f"{text}." for text in texts if text]


def _text(node: LexborNode) -> str:
    """The node's text, with a space where the page starts a new line or cell."""
    parts = []
    for child in node.traverse(include_text=True):
        if child.tag == "-text":
            parts.append(child.text_content or "")
        elif child.tag in _BLOCKS:
            parts.append(" ")
    return " ".join("".join(parts).split())
