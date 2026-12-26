import numpy as np
import pytest
from conftest import Page
from libzim.writer import Creator

from assistant import encyclopedia
from assistant.embed import DIMENSIONS
from assistant.encyclopedia import Encyclopedia


class WordEmbedder:
    """Texts with the same words get close vectors."""

    def passages(self, texts, batch):
        return np.stack([self.query(text) for text in texts])

    def query(self, text):
        vector = np.zeros(DIMENSIONS, np.float32)
        for word in encyclopedia._words(text):
            vector[sum(map(ord, word)) % DIMENSIONS] += 1
        return vector / (np.linalg.norm(vector) or 1)


def article(title, *paragraphs):
    text = "".join(
        f"<h2>Part {n}</h2><p>{p}</p>" if n else f"<p>{p}</p>" for n, p in enumerate(paragraphs)
    )
    return Page(title, f'<h1>{title}</h1><div id="mw-content-text">{text}</div>')


@pytest.fixture
def library(tmp_path):
    path = tmp_path / "wikipedia_test.zim"
    with Creator(path).config_indexing(True, "eng") as creator:
        creator.add_item(
            article(
                "Eiffel_Tower", "A tower in Paris.", "Construction ended in 1889.", "It is red."
            )
        )
        creator.add_item(article("Paris", "Paris is the capital of France.", "It has a tower."))
        creator.add_item(article("Bread", "Bread is baked from flour.", "Construction of ovens."))
        creator.add_redirection("La_dame_de_fer", "La dame de fer", "Eiffel_Tower", {})
        # How these files store the name of a section.
        creator.add_item(
            Page(
                "Eiffel's_tower_colour",
                """<meta http-equiv="refresh" content="0;URL='./Eiffel_Tower#Part_2'" />
                <a href="./Eiffel_Tower#Part_2">Eiffel's tower colour</a>""",
            )
        )
        creator.add_item(article("Category:Towers", "Eiffel Tower"))
    return Encyclopedia(path, WordEmbedder())


def test_the_article_named_in_the_query_comes_first(library):
    [[best, *_], *_] = library.search("when?", "eiffel tower construction ended 1889")
    assert (best.path, best.heading) == ("Eiffel_Tower", "Part 1")


def test_prefers_the_main_article(tmp_path):
    path = tmp_path / "names.zim"
    with Creator(path).config_indexing(True, "eng") as creator:
        creator.add_item(article("Michelangelo", "Born in 1475, a painter and sculptor of Italy."))
        creator.add_item(article("Michelangelo_Rampulla", "Michelangelo Rampulla, born 1962."))
    articles = Encyclopedia(path, WordEmbedder()).search("?", "michelangelo born")
    assert [passages[0].path for passages in articles] == ["Michelangelo", "Michelangelo_Rampulla"]
    assert articles[0][0].distance > articles[1][0].distance


def test_finds_articles_by_their_other_names(library):
    assert library._named("la dame de fer height") == ["Eiffel_Tower"]


def test_the_name_of_a_section_leads_to_its_article(library):
    assert library._named("eiffel's tower colour") == ["Eiffel_Tower"]


def test_the_built_in_search_gives_each_article_once_and_no_categories(library):
    assert library._found("eiffel tower") == ["Eiffel_Tower"]


def test_drops_words_that_no_article_has(library):
    assert "Bread" in library._found("flour bread zeppelin")


def test_nothing_found(library):
    assert library.find("?", "zeppelin") == []
