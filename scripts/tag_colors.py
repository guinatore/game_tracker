"""
Check the tag colours (TAG_COLORS of frontend/src/api/types.ts) in every theme of
frontend/src/styles/tokens.css: each one must be inside sRGB (else the browser clips it,
and it no longer matches the others' lightness), and readable as chip text on
--surface-2 (WCAG contrast, at least MIN_CONTRAST). Prints each colour, then exits 1 if
one fails, or can't be read. docs/tags.md, "Colours".

The OKLCH to sRGB conversion is Björn Ottosson's (bottosson.github.io/posts/oklab), the
contrast formula WCAG 2's (w3.org/TR/WCAG21, "contrast ratio").

Run from the project root:
    python -m scripts.tag_colors
"""

import math
import pathlib
import re
import sys

FRONTEND_SRC = pathlib.Path(__file__).parent.parent / "frontend" / "src"
TOKENS = FRONTEND_SRC / "styles" / "tokens.css"
TYPES = FRONTEND_SRC / "api" / "types.ts"
# WCAG's minimum for small text: the chips' text is 12px.
MIN_CONTRAST = 4.5
# A channel this far outside 0..1 still rounds to the same 8-bit value.
GAMUT_TOLERANCE = 1e-4


def _oklch_to_linear_srgb(lightness, chroma, hue_degrees):
    """Linear sRGB channels, outside 0..1 when the colour is outside sRGB."""
    a = chroma * math.cos(math.radians(hue_degrees))
    b = chroma * math.sin(math.radians(hue_degrees))
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )


def _hex_to_linear_srgb(hex_color):
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]


def _linear_srgb_to_hex(channels):
    def encode(c):
        c = min(max(c, 0), 1)
        return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055

    return "#" + "".join(f"{round(encode(c) * 255):02x}" for c in channels)


def _contrast(first, second):
    lighter, darker = sorted(
        (0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in (first, second)),
        reverse=True,
    )
    return (lighter + 0.05) / (darker + 0.05)


def _tag_colors():
    """TAG_COLORS of types.ts: the colours a person can pick."""
    names = re.search(r"TAG_COLORS = \[(.*?)\] as const", TYPES.read_text("utf-8"))
    return re.findall(r"'(\w+)'", names.group(1))


def _themes(css):
    """Each :root block, by selector, as {token: value}. A theme's block,
    :root[data-theme="..."], overrides some of :root's tokens and keeps the others."""
    blocks = {
        selector: dict(re.findall(r"--([\w-]+):\s*([^;]+);", body))
        for selector, body in re.findall(r"^(:root\S*) \{(.*?)^\}", css, re.M | re.S)
    }
    return {
        selector: {**blocks[":root"], **tokens} for selector, tokens in blocks.items()
    }


def _resolve(value, tokens):
    """The value with each var(--name) replaced by that token's value, nested ones too."""
    count = 1
    while count:
        value, count = re.subn(r"var\(--([\w-]+)\)", lambda m: tokens[m[1]], value)
    return " ".join(value.split())


def _to_linear_srgb(color):
    """A colour written oklch(L C H), L as a % or from 0 to 1, or #rrggbb."""
    if match := re.fullmatch(r"oklch\(([\d.]+)(%?) ([\d.]+) ([\d.]+)\)", color):
        lightness, percent, chroma, hue = match.groups()
        scale = 100 if percent else 1
        return _oklch_to_linear_srgb(
            float(lightness) / scale, float(chroma), float(hue)
        )
    if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        return _hex_to_linear_srgb(color)
    raise ValueError(f"Can't read the colour {color!r}: oklch(L C H) or #rrggbb")


def main():
    names = _tag_colors()
    failures = 0
    for selector, tokens in _themes(TOKENS.read_text(encoding="utf-8")).items():
        surface = _resolve(tokens["surface-2"], tokens)
        print(f"{selector}, on {surface}")
        for name in names:
            value = _resolve(tokens[f"tag-{name}"], tokens)
            color = _to_linear_srgb(value)
            in_srgb = all(-GAMUT_TOLERANCE <= c <= 1 + GAMUT_TOLERANCE for c in color)
            contrast = _contrast(color, _to_linear_srgb(surface))
            ok = in_srgb and contrast >= MIN_CONTRAST
            failures += not ok
            print(
                f"  {name:8} {value:20} {_linear_srgb_to_hex(color)}  "
                f"{'in sRGB' if in_srgb else 'OUTSIDE sRGB'}  "
                f"contrast {contrast:.1f}{'' if ok else '  FAILS'}"
            )
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
