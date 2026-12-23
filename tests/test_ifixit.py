"""The HTML here copies the structure of the library's pages, not their text."""

from assistant.ifixit import parse_page

GUIDE = """
<h1 class="guide-title"> Acme Laptop  Fan Replacement </h1>
<div id="guide-intro">
  <a href="../../User/1/Someone">Someone</a>
  <div class="details-item"><p class="item-title">Difficulty</p><p class="item-value">Easy</p></div>
  <div class="details-item"><p class="item-title">Steps</p><p class="item-value">2</p></div>
  <div class="details-item">
    <p class="item-title">Time Required</p><p class="item-value">No estimate</p></div>
  <div class="introduction-container"><h2>Introduction</h2>
    <div itemprop="description"><p>Fix a <b>noisy</b> fan.</p><p>Unplug it first</p></div></div>
</div>
<div class="item-list-tools"><ul>
  <li><p itemprop="name">Spudger</p></li><li><p itemprop="name">Tweezers</p></li></ul></div>
<ol><li class="step js-step"><h2>Step 1 <!-- Back Cover --></h2>
  <ul class="step-lines">
    <li class="level-0"><p>Remove the cover</p></li>
    <li class="level-1 bullet-line-icon-caution"><p>Don't bend it!</p></li></ul>
  <div class="js-comments"><div class="commentContent"><p>Worked for me</p></div></div></li>
<li class="step js-step"><ul class="step-lines"><li class="level-0">
  <p>Lift out the fan.</p></li></ul></li></ol>
<div class="conclusionText"><p>Reverse the steps.</p></div>
"""

DEVICE = """
<h1 class="banner-title">Acme Laptop</h1>
<p class="banner-blurb"><span itemprop="description">{summary}</span></p>
<div class="blurbListWide"><h3>Replacement Guides</h3><p>Fan</p></div>
<div id="wikiRenderedText">{wiki}</div>
<footer><p>128,220</p><p>Free manuals</p></footer>
"""


def sections(html):
    page = parse_page(html)
    return {section.heading: section.text for section in page.sections}


def test_guide():
    page = parse_page(GUIDE)
    assert (page.title, page.kind) == ("Acme Laptop Fan Replacement", "guide")
    assert sections(GUIDE) == {
        "Introduction": "Fix a noisy fan. Unplug it first. Tools: Spudger, Tweezers. "
        "Difficulty: Easy.",
        "Steps": "Step 1: Remove the cover. Don't bend it! Step 2: Lift out the fan. "
        "Reverse the steps.",
    }


def test_device_text_is_grouped_by_heading():
    wiki = """<p>Made in 2020.</p><h2>Specs</h2><ul><li><strong>Screen</strong>: 14"</li>
        <li><p>Two ports</p><ul><li>one USB-C</li></ul></li></ul>
        <table><tr><td>RAM</td><td>8 GB</td></tr></table>"""
    html = DEVICE.format(summary="A small laptop.", wiki=wiki)
    assert parse_page(html).kind == "device"
    assert sections(html) == {
        "Summary": "A small laptop.",
        "Overview": "Made in 2020.",
        "Specs": 'Screen: 14". Two ports one USB-C. RAM 8 GB.',
    }


def test_lists_of_websites_are_dropped():
    link = '<a href="../home/external_content?url=https%3A//example.com">Acme history</a>'
    wiki = f"<h2>Links</h2><ul><li>Site: {link}</li></ul><h2>Help</h2><ul><li>If it still fails after a reset, see {link}</li></ul>"  # noqa: E501
    assert sections(DEVICE.format(summary="", wiki=wiki)) == {
        "Help": "If it still fails after a reset, see Acme history."
    }


def test_pages_without_text_are_skipped():
    assert parse_page(DEVICE.format(summary=" ", wiki="")) is None
    assert parse_page("<h1>Someone</h1><p>Member since 2018</p>") is None
    assert parse_page("") is None
