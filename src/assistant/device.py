"""Tell whether a page is about the device in the question, by comparing names.

The language model is bad at this. Shown one right guide and two for other devices,
it regularly said that the library has no guide for the device.
"""

import re

# "iPhone 13 Pro" isn't an "iPhone 13", in either direction.
VARIANTS = frozenset("pro max plus mini ultra lite air se xl".split())


def same_device(title: str, query: str) -> bool:
    """Compare a page title with the English search query, which starts with the brand or model.

    When in doubt the answer is no: the model then gets all sources and decides itself.
    """
    wanted, found = _words(query), set(_words(title))
    # "S400C" also has to match a title with "S400C-UH51".
    found |= {part for word in found for part in word.split("-")}
    if not wanted or wanted[0] not in found:
        return False
    if any(re.search(r"\d", word) and word not in found for word in wanted):
        return False
    shared = found.intersection(wanted)
    return len(shared) >= 2 and VARIANTS.intersection(wanted) == VARIANTS & found


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:[-.][^\W_]+)*", text.lower())
