"""Draws the animation in the README: `python3 -I docs/images/draw.py`.

It is an SVG file that moves with CSS, drawn once for each of GitHub's themes. A reader who
has turned motion off sees the last picture, standing still.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

HERE = Path(__file__).parent
SANS = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SECONDS = 16
WIDTH, HEIGHT = 840, 388
# GitHub's own colours, so that the picture sits on the page.
THEMES = {
    "light": {
        "ink": "#1f2328", "quiet": "#59636e", "line": "#d1d9e0", "card": "#f6f8fa",
        "bad": "#cf222e", "good": "#1a7f37", "bad_fill": "#ffebe9", "good_fill": "#dafbe1",
    },
    "dark": {
        "ink": "#f0f6fc", "quiet": "#9198a1", "line": "#3d444d", "card": "#151b23",
        "bad": "#f85149", "good": "#3fb950", "bad_fill": "#3c1618", "good_fill": "#12331c",
    },
}  # fmt: skip

CODE = [
    "export async function loadOrder(id: string) {",
    "  const host = process.env.API_HOST ?? 'http://localhost:3000';",
    "  const response = await fetch(`${host}/orders/${id}`);",
    "  return response.json();",
    "}",
]
# Line number: (the corrected line, when it is found, when it is corrected, the start of the real message).
FINDINGS = {
    1: ("  const host = settings.API_HOST;", 3.0, 8.4,
        "Env var read with a silent fallback: a missing value quietly runs with the wrong config."),
    3: ("  return Order.parse(await response.json());", 4.8, 9.6,
        "External data is used without validation, so a shape change fails far from its cause."),
}  # fmt: skip


def picture(theme: str) -> str:
    colour = THEMES[theme]
    styles: list[str] = []
    shapes: list[str] = []

    def shown(start: float, end: float | None = None) -> str:
        """A class that is visible from start to end, or to the end of the round."""
        name = f"m{len(styles)}"
        stop = SECONDS - 0.5 if end is None else end
        frames = [(0, 0), (start, 0), (start + 0.4, 1), (stop, 1), (stop + 0.4, 0), (SECONDS, 0)]
        steps = "".join(f"{100 * at / SECONDS:.2f}%{{opacity:{value}}}" for at, value in frames)
        still = 1 if end is None else 0
        styles.append(f"@keyframes {name}{{{steps}}}.{name}{{opacity:{still};animation:{name} {SECONDS}s linear infinite}}")
        return name

    def text(x: float, y: float, words: str, size: float = 14, fill: str = "ink", weight: int = 400, font: str = SANS) -> str:
        return (
            f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{colour[fill]}" xml:space="preserve">{escape(words)}</text>'
        )

    def box(x: float, y: float, w: float, h: float, fill: str, stroke: str = "none", r: float = 8) -> str:
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{colour[fill]}" stroke="{colour.get(stroke, stroke)}"/>'

    def group(css_class: str, *inside: str) -> None:
        shapes.append(f'<g class="{css_class}">{"".join(inside)}</g>')

    shapes.append(text(24, 30, "src/orders.ts", 13, "quiet", 600))
    shapes.append(box(20, 42, 800, 146, "card", "line"))
    for n, line in enumerate(CODE):
        y = 72 + 25 * n
        if n not in FINDINGS:
            shapes.append(text(40, y, line, 14.5, font=MONO))
            continue
        corrected, found, fixed, _ = FINDINGS[n]
        group(shown(found, fixed), box(28, y - 17, 784, 24, "bad_fill", r=4))
        group(shown(0.1, fixed), text(40, y, line, 14.5, font=MONO))
        group(shown(fixed + 0.3), box(28, y - 17, 784, 24, "good_fill", r=4), text(40, y, corrected, 14.5, font=MONO))

    group(shown(1.4), text(24, 222, "$ git commit", 14.5, "ink", 600, MONO))
    for row, (n, (_, found, fixed, message)) in enumerate(FINDINGS.items()):
        y = 254 + 34 * row
        words = text(152, y, message, 14)
        group(shown(found, fixed), text(24, y, f"\u2717 line {n + 1}", 14.5, "bad", 600, MONO), words)
        group(shown(fixed + 0.3), text(24, y, f"\u2713 line {n + 1}", 14.5, "good", 600, MONO), text(152, y, message, 14, "quiet"))
    group(shown(6.2, 10.6), text(24, 326, "The commit is refused, and the agent reads why.", 14, "bad", 600))
    group(shown(11.0), text(24, 326, "$ git commit", 14.5, "ink", 600, MONO))
    group(shown(12.0), text(24, 358, "\u2713 Committed", 14.5, "good", 600, MONO))

    still = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    title = "A commit is refused for two mistakes, then goes through once both are corrected"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img"><title>{title}</title>'
        f"<style>{''.join(styles)}{still}</style>\n" + "\n".join(shapes) + "\n</svg>\n"
    )


if __name__ == "__main__":
    for theme in THEMES:
        (HERE / f"commit-{theme}.svg").write_text(picture(theme), encoding="utf-8")
