import pytest
from libzim.reader import Archive
from libzim.writer import Creator, Hint, Item, StringProvider
from test_ifixit import DEVICE, GUIDE

from assistant.survey import survey


class Page(Item):
    def __init__(self, path, content, mimetype="text/html"):
        super().__init__()
        self.path, self.content, self.mimetype = path, content, mimetype

    def get_path(self):
        return self.path

    def get_title(self):
        return self.path

    def get_mimetype(self):
        return self.mimetype

    def get_contentprovider(self):
        return StringProvider(self.content)

    def get_hints(self):
        return {Hint.FRONT_ARTICLE: self.mimetype == "text/html"}


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "test.zim"
    with Creator(path) as creator:
        creator.add_item(Page("Guide/Fan/1", GUIDE))
        creator.add_item(Page("Device/Laptop", DEVICE.format(summary="A laptop.", wiki="")))
        creator.add_item(Page("Device/Empty", DEVICE.format(summary="", wiki="")))
        creator.add_item(Page("images/fan", "not a page", "image/jpeg"))
        creator.add_redirection("Guide/Old", "Old name", "Guide/Fan/1", {})
    return Archive(path)


def test_counts_pages_once_and_ignores_images_and_redirects(archive):
    result = survey(archive, sample_size=1000)
    assert result["scale"] == 1
    assert result["pages"] == {"guide": 1, "device": 1}
    assert result["skipped"] == {"Device": 1}
    assert result["passages"] == 3
