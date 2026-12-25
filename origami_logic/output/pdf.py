"""Vector PDF from a drawing."""

from __future__ import annotations


def svg_to_pdf(svg: str, path: str) -> None:
    """Write the SVG as a vector PDF (needs the optional `cairosvg` package)."""
    try:
        import cairosvg
    except ImportError as err:
        raise RuntimeError("PDF output needs cairosvg: pip install cairosvg") from err
    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=path)


# --- FOLD ---------------------------------------------------------------------------
