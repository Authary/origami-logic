"""Models written in JavaScript, called from Python.

In the web page, Python itself runs inside a JavaScript engine (Pyodide), which is used directly. On
the command line, Node.js does the work, in one process that stays open.

A model gives two files: the module, unchanged, and a bridge: an expression whose value is a function
from the module to an object of functions. Their arguments and results travel as JSON; an Error they
throw comes back as a JavaScriptError."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..errors import FormulaError, LayoutError
from ..logic.formula import Const, Expr, Not, Var
from ..output.colours import MOUNTAIN, VALLEY
from ..output.fold import FoldedSheet

COLOURS = {"mountain": MOUNTAIN, "valley": VALLEY}  # given to the modules when they draw a pattern

_WORDS = re.compile(r"(?i)(iff|implies|not|and|or|xor|true|false)$")


def source_text(e: Expr, names: dict[str, str] | None = None) -> str:
    """The formula in the syntax shared by the designer's modules, with all its brackets. `names`:
    other names for the variables."""
    if isinstance(e, Var):
        name = names[e.name] if names else e.name
        if _WORDS.match(name):
            raise FormulaError(f"{name!r} cannot be the name of a variable in this model")
        return name
    if isinstance(e, Const):
        return "1" if e.value else "0"
    if isinstance(e, Not):
        return "!" + source_text(e.arg, names)
    sign = {"AND": "&", "NAND": "&", "OR": "|", "NOR": "|", "XOR": "^", "IMP": "->", "IFF": "<->"}[e.op]
    inner = f"({source_text(e.left, names)} {sign} {source_text(e.right, names)})"
    return "!" + inner if e.op in ("NAND", "NOR") else inner


_SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def short_names(names: list[str]) -> dict[str, str]:
    """What to write on drawings with room for one letter and an index, for at most 12 variables given in
    alphabetical order. Both ways keep this order."""
    if all(re.fullmatch(r"[^\W\d][0-9]?", v) for v in names):
        return {v: v.translate(_SUBSCRIPT) for v in names}
    return dict(zip(names, "αβγδεζηθικλμ"))


def legend(short: dict[str, str]) -> str:
    """The meaning of the Greek letters, if there are any."""
    return ", ".join(f"{s} = {v}" for v, s in short.items() if s != v.translate(_SUBSCRIPT))


_CALL = """(api => text => {
  try { const [name, args] = JSON.parse(text); return JSON.stringify({ result: api[name](...args) }); }
  catch (e) { return JSON.stringify({ error: String(e && e.message || e), known: !!e && e.constructor === Error }); }
})"""

# The module's and the bridge's paths, then one call per line
_NODE = """const fs = require('fs'), [module_, bridge] = process.argv.slice(-2);
const call = %s((0, eval)(fs.readFileSync(bridge, 'utf8'))(require(module_)));
require('readline').createInterface({ input: process.stdin }).on('line', l => process.stdout.write(call(l) + '\\n'));
""" % _CALL


class JavaScriptError(LayoutError):
    """An error the module raised on purpose: its message is for the user."""


class Module:
    def __init__(self, path: Path, bridge: Path, name: str):
        """`name`: the global variable by which the module makes itself known in a browser."""
        self.path, self.bridge, self.name = path, bridge, name
        self._send = None

    def __call__(self, function: str, *args):
        if self._send is None:
            self._send = self._pyodide() if sys.platform == "emscripten" else self._node()
        answer = json.loads(self._send(json.dumps([function, args])))
        if "error" in answer:
            if answer["known"]:
                raise JavaScriptError(answer["error"])
            raise RuntimeError(f"{self.path.name}: {answer['error']}")  # a bug
        return answer.get("result")

    def _pyodide(self):
        from pyodide.code import run_js
        run_js(self.path.read_text(encoding="utf-8"))
        return run_js(f"{_CALL}(({self.bridge.read_text(encoding='utf-8')})(self.{self.name}))")

    def _node(self):
        node = shutil.which("node") or shutil.which("nodejs")
        if not node:
            raise LayoutError("this model is written in JavaScript: outside the web page, it needs "
                              "Node.js (https://nodejs.org)")
        process = subprocess.Popen([node, "-e", _NODE, "--", str(self.path), str(self.bridge)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")

        def send(line: str) -> str:
            try:
                process.stdin.write(line + "\n")
                process.stdin.flush()
                answer = process.stdout.readline()
            except BrokenPipeError:
                answer = ""
            if not answer:
                self._send = None  # start again next time
                raise RuntimeError(f"Node.js stopped while running {self.path.name}")
            return answer
        return send


def sheet_of(fold: dict, layers: str, inputs: dict | None = None) -> FoldedSheet:
    """The FOLD file of one of the designer's modules. `layers`: its own field for the order of the faces."""
    return FoldedSheet(fold["vertices_coords"], fold["edges_vertices"], fold["edges_assignment"],
                       fold["faces_vertices"], fold["edges_foldAngle"],
                       fold["file_frames"][0]["vertices_coords"], fold[layers], inputs=inputs)
