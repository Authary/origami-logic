"""Small pieces of SVG shared by the models."""

from __future__ import annotations

import re
from xml.sax.saxutils import escape, unescape

SERIF = "Georgia, serif"  # of the models drawn as pictures
FONT = "'Zen Kaku Gothic New','Hiragino Sans',Arial,sans-serif"


def num(x) -> str:
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def text(x, y, size, content, fill, anchor="start", weight=400, opacity=1.0) -> str:
    fade = f' opacity="{opacity}"' if opacity < 1 else ""
    return (f'<text x="{num(x)}" y="{num(y)}" font-size="{num(size)}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}"{fade}>{escape(content)}</text>')


def document(w, h, body, title, ground=None, font=FONT) -> str:
    paint = f'<rect width="{num(w)}" height="{num(h)}" fill="{ground}"/>\n' if ground else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {num(w)} {num(h)}" width="{num(w)}" '
            f'height="{num(h)}" font-family="{font}">\n<title>{escape(title)}</title>\n'
            + paint + "\n".join(body) + "\n</svg>")


def wrap(content, width, most=3) -> list[str]:
    lines = [""]
    for word in content.split(" "):
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines if len(lines) <= most else [*lines[:most - 1], lines[most - 1] + " …"]


def _size(svg: str) -> tuple[float, float]:
    head = svg[:svg.index(">")]
    return tuple(float(re.search(rf' {k}="([\d.]+)"', head).group(1)) for k in ("width", "height"))


def embed(svg: str, x, y) -> tuple[str, float, float]:
    """A whole drawing, to place inside another, and its size."""
    return (svg.replace("<svg ", f'<svg x="{num(x)}" y="{num(y)}" ', 1), *_size(svg))


def frame(svg: str, title, ground) -> str:
    """A drawing made elsewhere, with a title and a ground."""
    w, h = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups()
    i = svg.index(">") + 1
    return f'{svg[:i]}<title>{escape(title)}</title><rect width="{w}" height="{h}" fill="{ground}"/>{svg[i:]}'


def under(svg: str, caption: str, fill, size=20.0) -> str:
    """The drawing with a caption under it, on as many lines as needed."""
    w, h = _size(svg)
    lines = wrap(caption, max(10, int(w / (0.55 * size))), 12)
    height = h + 1.4 * size * len(lines) + 0.6 * size
    head = svg[:svg.index(">") + 1].replace(f'viewBox="0 0 {num(w)} {num(h)}"', f'viewBox="0 0 {num(w)} {num(height)}"'
                                            ).replace(f' height="{num(h)}"', f' height="{num(height)}"')
    words = "".join(text(w / 2, h + 1.4 * size * (i + 1), size, l, fill, "middle") for i, l in enumerate(lines))
    return head + svg[svg.index(">") + 1:svg.rindex("</svg>")] + words + "</svg>"


def room_for_text(svg: str, pad=4.0) -> str:
    """The drawing enlarged if some of its texts, centred or ending at a point, stick out, at the same width as before."""
    w, h = _size(svg)
    x0, y0, x1, y1 = 0.0, 0.0, w, h
    for x, y, anchor, size, words in re.findall(r'<text x="([-\d.]+)" y="([-\d.]+)" text-anchor="(middle|end)" '
                                                r'font-size="([\d.]+)"[^>]*>([^<]*)<', svg):
        x, y, size = float(x), float(y), float(size)
        half = 0.32 * size * len(unescape(words))
        middle = x if anchor == "middle" else x - half
        x0, x1 = min(x0, middle - half - pad), max(x1, middle + half + pad)
        y0, y1 = min(y0, y - 0.8 * size - pad), max(y1, y + 0.25 * size + pad)
    if (x0, y0, x1, y1) == (0, 0, w, h):
        return svg
    W, H = x1 - x0, y1 - y0
    inside = svg[svg.index(">") + 1:svg.rindex("</svg>")]
    font = re.search(r'font-family="[^"]*"', svg)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {num(W)} {num(H)}" width="{num(w)}" '
            f'height="{num(H * w / W)}" {font.group(0) if font else ""}>'
            f'<g transform="translate({num(-x0)} {num(-y0)})">{inside}</g></svg>')


def step_sheet(title, lines, top, sections, limit, ink, ground, W=900.0) -> tuple[str, int]:
    """A sheet of folding steps, and their number. `lines` go under the title; `top(y)` gives what
    comes before the steps and its height; `sections` are (name, steps), a step being a function that
    draws it (elements 284 wide, height) and its text. At most `limit` steps are drawn."""
    count = sum(len(s) for _, s in sections)
    left = min(count, limit or count)
    if left < count:
        lines = [*lines, f"The first {left} of {count} steps."]
    head = wrap(title, 62, 4)
    body = [text(12, 34 + 28 * i, 24, l, ink, weight=700) for i, l in enumerate(head)]
    y = 32 + 28 * len(head)
    for l in (part for line in lines for part in wrap(line, 120, 6)):
        body.append(text(12, y, 14, l, ink))
        y += 20
    drawing, h = top(y)
    body += drawing
    y += h + 40
    n = 0
    for name, part in sections:
        part = part[:left - n]
        if not part:
            break
        for i, l in enumerate(wrap(name, 75, 4)):
            y += 24 * (i > 0)
            body.append(text(12, y, 18, l, ink, weight=700))
        y += 14
        for row in range(0, len(part), 3):
            cells = [(draw(), words) for draw, words in part[row:row + 3]]
            tall = max(h for (_, h), _ in cells)
            for i, ((drawing, h), words) in enumerate(cells):
                x = 12 + i * 296
                n += 1
                body += [f'<rect x="{x}" y="{num(y)}" width="284" height="{num(tall)}" fill="{ground}"/>',
                         f'<g transform="translate({x} {num(y + (tall - h) / 2)})">',
                         *([drawing] if isinstance(drawing, str) else drawing), "</g>"]
                body += [text(x, y + tall + 17 + 15 * j, 12.5, l, ink)
                         for j, l in enumerate(wrap(f"{n}. {words}", 42, 4))]
            y += tall + 78
        y += 14
    return document(W, y, body, title, "#fff"), count
