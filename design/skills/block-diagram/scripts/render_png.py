"""Render an SVG or an HTML diagram to PNG with Playwright Chromium.

    uv run --no-project --with playwright==1.65.2 python render_png.py IN.(svg|html) OUT.png
        [--scale 2] [--selector SEL] [--theme dark]

SVG: the <svg> element is captured. HTML: the .canvas element, or --selector. --theme dark sets
data-theme="dark" on an HTML document (stack-diagram files); for an SVG render the -dark.svg.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path


def option(args: list[str], name: str, default: str) -> str:
    if name not in args:
        return default
    i = args.index(name)
    value = args[i + 1]
    del args[i : i + 2]
    return value


def main(argv: Sequence[str] | None = None) -> None:
    from playwright.sync_api import sync_playwright

    args = list(sys.argv[1:] if argv is None else argv)
    scale = float(option(args, "--scale", "2"))
    selector = option(args, "--selector", "")
    theme = option(args, "--theme", "light")
    if len(args) != 2:
        sys.exit(__doc__)
    src, out = Path(args[0]).resolve(), Path(args[1])
    selector = selector or ("svg" if src.suffix == ".svg" else ".canvas")
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--font-render-hinting=none"])
        page = browser.new_page(viewport={"width": 1400, "height": 1000}, device_scale_factor=scale)
        page.goto(src.as_uri())
        if theme == "dark" and src.suffix == ".html":
            page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
        page.wait_for_timeout(300)
        element = page.query_selector(selector)
        if element is None:
            sys.exit(f"selector {selector!r} not found in {src.name}")
        element.screenshot(path=str(out))
        browser.close()
    print(f"rendered {out}")


if __name__ == "__main__":
    main()
