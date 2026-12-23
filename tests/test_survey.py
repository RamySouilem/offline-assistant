from assistant.survey import survey


def test_counts_pages_once_and_ignores_images_and_redirects(archive):
    result = survey(archive, sample_size=1000)
    assert result["scale"] == 1
    assert result["pages"] == {"guide": 1, "device": 1}
    assert result["skipped"] == {"Device": 1, "User": 1}
    assert result["passages"] == 3
