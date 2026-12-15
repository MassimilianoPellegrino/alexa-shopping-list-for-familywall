"""The coverage badge drawn for the README."""

import xml.etree.ElementTree as ET

import pytest

from scripts.coverage_badge import badge, color, main


@pytest.mark.parametrize(
    "percent, expected",
    [(100, "#4c1"), (95, "#4c1"), (94, "#97ca00"), (80, "#dfb317"), (60, "#fe7d37"), (12, "#e05d44")],
)
def test_the_color_follows_the_percentage(percent, expected):
    assert color(percent) == expected


def test_the_badge_is_valid_svg_with_the_value():
    svg = ET.fromstring(badge(97))  # noqa: S314 - our own output, not untrusted input
    assert svg.get("aria-label") == "coverage: 97%"
    assert svg.get("width") == str(61 + 8 * 3 + 13)


def test_main_writes_the_badge(capsys):
    assert main(["100"]) == 0
    assert "coverage: 100%" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["97.5"], ["101"], ["abc"], ["1", "2"]])
def test_main_rejects_anything_but_a_percentage(argv, capsys):
    assert main(argv) == 1
    assert "Usage" in capsys.readouterr().err
