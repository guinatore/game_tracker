"""
Check the tag colours of frontend/src/styles/tokens.css in both colour modes: each one
must be inside sRGB (else the browser clips it, and it no longer matches the others'
lightness), and readable as chip text on --surface-2 (WCAG contrast, at least
MIN_CONTRAST). Prints each colour, then exits 1 if one fails. docs/tags.md, "Colours".

The OKLCH to sRGB conversion is Björn Ottosson's (bottosson.github.io/posts/oklab), the
contrast formula WCAG 2's (w3.org/TR/WCAG21, "contrast ratio").

Run from the project root:
    python -m scripts.tag_colors
"""

import math
import pathlib
import re
import sys

TOKENS = (
    pathlib.Path(__file__).parent.parent / "frontend" / "src" / "styles" / "tokens.css"
)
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


def _blocks(css):
    """The dark block (:root) and the light one, as {token: value}."""
    dark, light = re.search(
        r":root \{(.*?)\n\}.*:root\[data-theme=\"light\"\] \{(.*?)\n\}", css, re.S
    ).groups()
    return [
        dict(re.findall(r"--([\w-]+):\s*([^;]+);", block)) for block in (dark, light)
    ]


def main():
    dark, light = _blocks(TOKENS.read_text(encoding="utf-8"))
    # --tag-red: oklch(var(--tag-lightness) var(--tag-chroma) 25): the hue is 25.
    hues = {
        name.removeprefix("tag-"): float(value.split()[-1].rstrip(")"))
        for name, value in dark.items()
        if value.startswith("oklch(var(--tag-lightness)")
    }
    failures = 0
    # The light block only overrides some tokens: the dark block's are the defaults.
    for mode, tokens in (("dark", dark), ("light", {**dark, **light})):
        lightness = float(tokens["tag-lightness"].rstrip("%")) / 100
        chroma = float(tokens["tag-chroma"])
        surface = tokens["surface-2"]
        print(f"{mode}: lightness {lightness:.0%}, chroma {chroma}, on {surface}")
        for name, hue in hues.items():
            color = _oklch_to_linear_srgb(lightness, chroma, hue)
            in_srgb = all(-GAMUT_TOLERANCE <= c <= 1 + GAMUT_TOLERANCE for c in color)
            contrast = _contrast(color, _hex_to_linear_srgb(surface))
            ok = in_srgb and contrast >= MIN_CONTRAST
            failures += not ok
            print(
                f"  {name:8} {_linear_srgb_to_hex(color)}  "
                f"{'in sRGB' if in_srgb else 'OUTSIDE sRGB'}  "
                f"contrast {contrast:.1f}{'' if ok else '  FAILS'}"
            )
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
