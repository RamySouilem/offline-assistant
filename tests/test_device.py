import pytest

from assistant.device import same_device


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("LG G5 Battery Replacement", "lg g5 battery replacement"),
        ("Sony Xperia XZ1 Compact Vibration Motor Replacement", "Xperia XZ1 Compact vibration"),
        ("ASUS ROG G751-JT Fan Replacement", "Asus G751 fan replacement"),
        ("Motorola Edge (2022) Front Camera Replacement", "Motorola Edge camera 2022"),
        ("iPhone 13 Pro Screen Replacement", "iPhone 13 Pro screen"),
    ],
)
def test_same_device(title, query):
    assert same_device(title, query)


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("LG G5 Battery Replacement", "LG G6 battery replacement"),
        ("Google Pixel Screen Replacement", "Google Pixel 9 screen replacement"),
        ("iPhone 13 Screen Replacement", "iPhone 13 Pro screen replacement"),
        ("iPhone 13 Pro Screen Replacement", "iPhone 13 screen replacement"),
        ('MacBook Pro 15" Battery Replacement', "iPhone 15 Pro battery replacement"),
        ("HTC Vive OLED Screen Replacement", "Steam Deck OLED screen replacement"),
        ("OnePlus 3 Back Cover Replacement", "ون بلس 3 back cover"),
        ("Anything", ""),
    ],
)
def test_another_device_or_unsure(title, query):
    assert not same_device(title, query)
