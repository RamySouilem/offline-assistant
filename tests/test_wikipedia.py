from assistant.wikipedia import FACTS, INTRODUCTION, parse_article

ARTICLE = """
<html><head><title>Mars</title></head><body>
<h1>Mars</h1>
<div id="mw-content-text"><div class="mw-parser-output">
<section>
<div class="hatnote">This article is about the planet.</div>
<table class="infobox"><tr><th colspan="2">Mars</th></tr>
<tr><th>Mass</th><td>6.4×10<sup>23</sup> kg<sup class="reference">[3]</sup></td></tr></table>
<p>Mars is the <a href="x">fourth</a> planet.<sup class="reference">[1]</sup></p>
</section>
<section><h2>Geology</h2><p>It has iron.</p>
<section><h3>Volcanoes</h3><p>Olympus Mons is the tallest.</p>
<ul><li>Arsia Mons<ul><li>inside</li></ul></li></ul></section></section>
<section><h2>Moons</h2><p>Two.</p><table class="wikitable"><tr><td>12</td></tr></table></section>
<section><h2>See also</h2><ul><li>Venus</li></ul>
<h3>Lists</h3><ul><li>Planets</li></ul></section>
</div></div></body></html>
"""


def test_reads_the_text_of_an_article():
    page = parse_article(ARTICLE)
    assert page.title == "Mars"
    assert [(s.heading, s.text) for s in page.sections] == [
        (INTRODUCTION, "Mars is the fourth planet."),
        (FACTS, "Mass: 6.4×10^23 kg."),
        ("Geology", "It has iron."),
        ("Geology, Volcanoes", "Olympus Mons is the tallest. Arsia Mons inside."),
        ("Moons", "Two."),
    ]


def test_keeps_the_facts_of_an_article_without_headings():
    short = ARTICLE.split("</section>")[0] + "</section></div></div></body></html>"
    assert [s.heading for s in parse_article(short).sections] == [INTRODUCTION, FACTS]


def test_pages_without_an_article_have_no_text():
    assert parse_article("<h1>Main page</h1>") is None
    assert parse_article('<h1>Empty</h1><div id="mw-content-text"></div>') is None
