"""Build the web page: python3 tools/build_web.py [--serve]

Writes site/, plain files that any web host can serve. --serve also opens them on
http://localhost:8000 (a page opened directly from the disk cannot start Python)."""

import argparse
import functools
import http.server
import shutil
import webbrowser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(site: Path = ROOT / "site") -> Path:
    site.mkdir(exist_ok=True)
    for f in (ROOT / "web").iterdir():
        shutil.copy(f, site / f.name)
    with zipfile.ZipFile(site / "origami_logic.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((ROOT / "origami_logic").rglob("*")):
            if f.suffix in (".py", ".json", ".js"):
                z.write(f, f.relative_to(ROOT))
    return site


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    site = build()
    print(f"built {site}")
    if args.serve:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=site)
        url = f"http://localhost:{args.port}"
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
        except OSError as e:
            ap.exit(1, f"cannot use port {args.port} ({e.strerror}). If the page is already being "
                       f"served, open {url}; otherwise add --port {args.port + 1}\n")
        print(f"The page is at {url} (Ctrl+C to stop)", flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
