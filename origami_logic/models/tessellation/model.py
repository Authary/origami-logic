"""Tessellation: the formula as a tile of creases, whose copies join side by side on one uncut sheet,
and fold flat, exactly when the formula is true; the "logic tessellation" handoff (docs/tessellation.md).

The model is the designer's own JavaScript, tessera.js. This file adapts it to the interface of the
models; the formulas are read here, and handed over as text."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...errors import LayoutError, SettingError
from ...output.fold import FoldedSheet
from ...output.svg import document, embed, frame, num, room_for_text, step_sheet, text, under
from ..base import FoldingModel, Pattern, Setting
from ..javascript import COLOURS, Module, legend, sheet_of, short_names, source_text

HERE = Path(__file__).parent
GROUND, INK, GREY, BROKEN = "#17b3a6", "#06282b", "#9aa5a8", "#ff3b2f"
MAX_VARS = 10  # tessera.js's own limit
COLUMNS = 3  # copies side by side
_tessera = Module(HERE / "tessera.js", HERE / "bridge.js", "Tessera")


@dataclass
class TilePattern(Pattern):
    names: dict[str, str]  # as written on the drawings
    source: str  # the formula, for tessera.js
    facts: dict

    def ask(self, function: str, *args):
        return _tessera(function, self.source, self.settings["form"] == "reduced", self.settings["petals"], *args)

    def inputs(self, env) -> dict[str, bool]:
        """The assignment, for tessera.js."""
        return {self.names[v]: b for v, b in self.values(env).items()}


class TessellationModel(FoldingModel):
    name = "tessellation"
    description = "Tessellation: tiles that join only when true"
    output_name = "the tiles join"
    forced_text = "decided by which creases are folded"
    unfolded_name = "Tiled sheet"
    settings = (
        Setting("form", "Tile", default="written", choices=(
            ("written", "As written"), ("reduced", "Reduced"))),
        Setting("petals", "Points of the rosette", default=6, low=3, high=12),
        Setting("show", "Sheet", default="colours", view=True, choices=(
            ("colours", "Colours of the folded paper"), ("creases", "Mountains and valleys"))),
    )
    scroll = True
    in_javascript = True

    def build(self, p: Pattern) -> TilePattern:
        names = sorted(p.variables)
        if len(names) > MAX_VARS:
            raise LayoutError(f"a tile is limited to {MAX_VARS} variables")
        petals = p.settings["petals"]
        if petals != int(petals):
            raise SettingError("petals must be a whole number")
        p.settings["petals"] = int(petals)
        short = short_names(names)
        out = TilePattern(p.text, p.expr, names, p.settings, short, source_text(p.expr, short), {})
        out.facts = out.ask("compile")
        return out

    def describe(self, p: TilePattern) -> list[str]:
        n, paper = len(p.facts["creases"]), p.facts["paper"]
        out = [f"{paper[0].lower()}{paper[1:].rstrip('.')}",
               f"the tile has {n or 'no'} upright crease{'s' * (n != 1)}: fold those whose label is true, leave the others "
               "flat (x⊕y: true when an odd number of them are; •: always folded)",
               "the two crossing creases turn at every folded crease. If they leave the tile at the height where they "
               "entered it, the next tile fits, and the formula is true"]
        if legend(p.names):
            out.append(f"on the drawing, {legend(p.names)}")
        return out

    def outcome(self, p: TilePattern, env):
        return p.ask("value", p.inputs(env)), True

    def folding_notes(self, p: TilePattern, env) -> list[str]:
        n = len(p.facts["creases"])
        folded = f"{p.ask('folded', p.inputs(env))} of the {n} upright creases folded in each tile; " if n else ""
        if self.outcome(p, env)[0]:
            return [f"{folded}the creases run on from tile to tile: the formula is true"]
        return [f"{folded}the crossing creases stop dead at every seam, at the red points: the formula is false, and this "
                "sheet cannot be folded flat",
                "a single column of these tiles does fold: it is what the folded paper and the FOLD file show"]

    def to_svg(self, p: TilePattern, env=None) -> str:
        if env is None:
            return self._all_ways(p)
        sheet, w, h = embed(self._sheet(p, env), 0, 0)
        tile = self._tile(p, env)
        _, w2, h2 = embed(tile, 0, 0)
        return document(w, h + h2 + 60, [sheet, text(w / 2, h + 30, 18, "One tile", INK, "middle", 700),
                                         embed(tile, (w - w2) / 2, h + 44)[0]], p.title(env), GROUND)

    def _sheet(self, p: TilePattern, env) -> str:
        f, creases = p.facts, p.settings["show"] == "creases"
        rows = p.settings["petals"] if creases else max(2, min(6, round(1.9 * f["W"] / f["H"])))
        return p.ask("sheet", p.inputs(env), {"width": 900, "cols": COLUMNS, "rows": rows, "creases": creases,
                                              "colors": COLOURS})

    def _tile(self, p: TilePattern, env) -> str:
        """The tile with its labels, on white, for the given inputs."""
        f = p.facts
        scale = max(280 / f["H"], 30 / f["thinnest"])
        tile = p.ask("tile", p.inputs(env), {"width": min(880, 28 + f["W"] * scale), "colors": COLOURS})
        tile = frame(room_for_text(tile), "One tile", "#fff")
        return under(tile, legend(p.names), INK, 14) if legend(p.names) else tile

    def _all_ways(self, p: TilePattern) -> str:
        """The tile with all the ways the crossing creases can go."""
        f = p.facts
        k = min(800 / f["W"], 560 / f["H"])
        # labels too long for their column are written higher
        ends, places = [], []
        for c in f["creases"]:
            half = 0.3 * 14 * len(c["label"]) + 3
            x = c["x"] * k
            level = next((i for i, e in enumerate(ends) if e <= x - half), len(ends))
            ends[level:level + 1] = [x + half]
            places.append((x, level, c["label"]))
        left, top = 50, 24 + 17 * max(1, len(ends))
        w, h = f["W"] * k, f["H"] * k

        def line(x0, y0, x1, y1, style):
            return (f'<path d="M{num(left + x0)} {num(top + y0)}L{num(left + x1)} {num(top + y1)}" {style}/>')
        body = [f'<rect x="{left}" y="{top}" width="{num(w)}" height="{num(h)}" fill="#fff" stroke="{INK}" stroke-width="1.6"/>']
        for x, level, label in places:
            body.append(line(x, -4 - 17 * level, x, h, f'stroke="{GREY}"'))
            body.append(text(left + x, top - 8 - 17 * level, 14, label, INK, "middle"))
        for x0, x1, w0, w1 in p.ask("paths"):
            for y, s in ((f["yA"], f["t"]), (f["yB"], -f["t"])):
                body.append(line(x0 * k, (y + s * w0) * k, x1 * k, (y + s * w1) * k,
                                 f'stroke="{INK}" stroke-width="1.6" stroke-linecap="round"'))
        for y, s in ((f["yA"], f["t"]), (f["yB"], -f["t"])):  # the total is 0 or 2 at the end of the tile
            for x, total, name, colour in ((0, 0, "", COLOURS["valley"]), (w, 0, "T", COLOURS["valley"]), (w, 2, "F", BROKEN)):
                cy = top + (y + s * total) * k
                body.append(f'<circle cx="{num(left + x)}" cy="{num(cy)}" r="6" fill="{colour}" stroke="#fff" stroke-width="1.5"/>')
                if name:
                    body.append(text(left + x + 13, cy + 5, 15, name, INK, weight=700))
        svg = room_for_text(document(w + 2 * left, top + h + 20, body, p.text))
        svg = under(svg, "All the ways the two crossing creases can go. The next tile fits if they come out at T, "
                         "the height where they came in.", INK, 15)
        return frame(under(svg, legend(p.names), INK, 15) if legend(p.names) else svg, p.text, "#fff")

    def figure(self, formula, assignment=None, state=None) -> str:
        p = self.compile(formula)
        return frame(self._sheet(p, assignment), p.title(assignment), GROUND)

    def to_paper(self, p: TilePattern, env) -> str:
        svg = p.ask("paper", p.inputs(env), {"width": 860, "height": 760, "cols": COLUMNS if self.outcome(p, env)[0] else 1})
        rows = p.settings["petals"]
        words = (f"A sheet of {COLUMNS} × {rows} tiles, folded flat." if self.outcome(p, env)[0] else
                 f"The formula is false: only a single column of {rows} tiles folds flat, not a sheet with tiles side by side.")
        return frame(under(svg, words, INK, 18), p.title(env), GROUND)

    def to_steps(self, p: TilePattern, env, limit=None):
        def top(y):
            tile, _, h = embed(self._tile(p, env), 12, y)
            return [tile], h

        def draw(svg):
            step, _, h = embed(svg, 6, 6)
            return step, h + 12
        steps = [(lambda s=s: draw(s["svg"]), s["text"])
                 for s in p.ask("steps", p.inputs(env), {"width": 272, "cols": COLUMNS, "colors": COLOURS})]
        values = ", ".join(f"{v} = {'T' if b else 'F'}" for v, b in p.values(env).items())
        return step_sheet(p.text, [values, p.facts["paper"]] if values else [p.facts["paper"]], top,
                          [("Folding the sheet", steps)], limit, INK, GROUND)

    def sheet(self, p: TilePattern, env=None) -> FoldedSheet:
        if env is not None:
            return sheet_of(p.ask("fold", p.inputs(env)), "tessera:faces_layer", p.values(env))
        # one tile with its upright creases: the crossing ones depend on the inputs
        xs = [0, *(c["x"] for c in p.facts["creases"]), p.facts["W"]]
        n = len(xs)
        points = [[x, y] for y in (0, p.facts["H"]) for x in xs]
        edges = [[i, i + n] for i in range(n)] + [[i + r, i + r + 1] for r in (0, n) for i in range(n - 1)]
        marks = ["B" if i in (0, n - 1) else "U" for i in range(n)] + ["B"] * (2 * n - 2)
        return FoldedSheet(points, edges, marks, [[i, i + 1, i + 1 + n, i + n] for i in range(n - 1)])
