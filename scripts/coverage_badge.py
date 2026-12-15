"""Draw the coverage badge shown in the README, with no external service.

CI runs it after the tests and publishes the SVG on the `badges` branch:

    python scripts/coverage_badge.py 97 > coverage.svg

The argument is the total coverage in percent, as printed by
`coverage report --format=total`.
"""

import sys

# Lowest percentage for each color, best first; the colors are the usual badge ones.
_COLORS = ((95, "#4c1"), (90, "#97ca00"), (75, "#dfb317"), (60, "#fe7d37"), (0, "#e05d44"))
_LABEL = "coverage"
_LABEL_WIDTH = 61

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" \
aria-label="{label}: {value}">
<title>{label}: {value}</title>
<linearGradient id="s" x2="0" y2="100%">
<stop offset="0" stop-color="#bbb" stop-opacity=".1"/><stop offset="1" stop-opacity=".1"/>
</linearGradient>
<clipPath id="r"><rect width="{width}" height="20" rx="3" fill="#fff"/></clipPath>
<g clip-path="url(#r)">
<rect width="{label_width}" height="20" fill="#555"/>
<rect x="{label_width}" width="{value_width}" height="20" fill="{color}"/>
<rect width="{width}" height="20" fill="url(#s)"/>
</g>
<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
<text x="{label_x}" y="15" fill="#010101" fill-opacity=".3">{label}</text>
<text x="{label_x}" y="14">{label}</text>
<text x="{value_x}" y="15" fill="#010101" fill-opacity=".3">{value}</text>
<text x="{value_x}" y="14">{value}</text>
</g>
</svg>
"""


def color(percent: int) -> str:
    return next(c for minimum, c in _COLORS if percent >= minimum)


def badge(percent: int) -> str:
    value = "%d%%" % percent
    value_width = 8 * len(value) + 13
    return _SVG.format(
        label=_LABEL,
        value=value,
        color=color(percent),
        width=_LABEL_WIDTH + value_width,
        label_width=_LABEL_WIDTH,
        value_width=value_width,
        label_x=_LABEL_WIDTH / 2,
        value_x=_LABEL_WIDTH + value_width / 2,
    )


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not argv[0].strip().isdigit() or int(argv[0]) > 100:
        print("Usage: python scripts/coverage_badge.py PERCENT (0-100)", file=sys.stderr)
        return 1
    sys.stdout.write(badge(int(argv[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
