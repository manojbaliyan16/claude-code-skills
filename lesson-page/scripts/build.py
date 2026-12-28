#!/usr/bin/env python3
"""Assemble <workdir>/draft.html from page.json, body.html and page.js."""
import html
import json
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FONTS = (
    "https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@600;700&family=Inter:wght@400;600;700"
    "&family=Source+Code+Pro:wght@400;600&display=swap"
)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: build.py <workdir>")
    work = Path(sys.argv[1])
    meta = json.loads((work / "page.json").read_text())
    css = (ASSETS / "base.css").read_text()
    base_js = (ASSETS / "base.js").read_text()
    body = (work / "body.html").read_text()
    js_file = work / "page.js"
    page_js = js_file.read_text() if js_file.exists() else ""
    draft = work / "draft.html"
    draft.write_text(
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f"<title>{html.escape(meta['title'])}</title>\n"
        f'<link href="{FONTS}" rel="stylesheet">\n<style>\n{css}</style>\n</head>\n<body>\n'
        f"{body}\n<script>\n{base_js}</script>\n<script>\n{page_js}</script>\n</body>\n</html>\n"
    )
    print(draft)


if __name__ == "__main__":
    main()
