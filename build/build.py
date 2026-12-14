#!/usr/bin/env python3
"""
Build the Engineering Library PDFs.

Each book lives in src/<book-folder>/ and contains:
  book.json        -> {"number": "00", "title": "...", "subtitle": "...", "file": "00-Start-Here"}
  *.md             -> chapters, concatenated in filename order

Usage:
  .venv/bin/python build/build.py            # build all books
  .venv/bin/python build/build.py 00 03      # build only books whose number starts with these
"""
import json
import re
import sys
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
OUT = ROOT / "pdf"
HTML_OUT = ROOT / "build" / "html"
CSS = (ROOT / "build" / "style.css").read_text()

EXTENSIONS = [
    "extra",          # tables, fenced code, footnotes, attr_list, def_list, md_in_html
    "admonition",     # !!! note "Title"
    "codehilite",
    "toc",
    "sane_lists",
]
EXT_CONFIG = {
    "codehilite": {"guess_lang": False, "css_class": "highlight"},
    "toc": {"toc_depth": "1-2", "permalink": False},
}


def load_book(folder: Path):
    meta = json.loads((folder / "book.json").read_text())
    chapters = sorted(p for p in folder.glob("*.md"))
    text = "\n\n".join(p.read_text() for p in chapters)
    return meta, text


def render_html(meta, text):
    md = markdown.Markdown(extensions=EXTENSIONS, extension_configs=EXT_CONFIG)
    body = md.convert(text)
    toc = md.toc
    from pygments.formatters import HtmlFormatter
    pyg = HtmlFormatter(style="friendly").get_style_defs(".highlight")
    cover = f"""
    <section class="cover">
      <div class="cover-series">The Engineering Library &middot; 2026 Edition</div>
      <div class="cover-number">Book {meta['number']}</div>
      <h1 class="cover-title">{meta['title']}</h1>
      <div class="cover-subtitle">{meta['subtitle']}</div>
      <div class="cover-foot">Taught from first principles, in plain English, with real examples.</div>
    </section>
    <section class="toc-page">
      <h2 class="toc-heading">Contents</h2>
      {toc}
    </section>
    """
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{meta['title']}</title>
<style>{CSS}\n{pyg}</style></head>
<body>{cover}<main>{body}</main></body></html>"""


FOOTER = """
<div style="font-size:8px;width:100%;padding:0 14mm;color:#888;font-family:-apple-system,Helvetica,Arial;display:flex;justify-content:space-between;">
  <span>{title}</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span>
</div>"""


def build(filters):
    OUT.mkdir(exist_ok=True)
    HTML_OUT.mkdir(parents=True, exist_ok=True)
    folders = sorted(p for p in SRC.iterdir() if (p / "book.json").exists())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        for folder in folders:
            meta, text = load_book(folder)
            if filters and not any(meta["number"].startswith(f) for f in filters):
                continue
            html = render_html(meta, text)
            html_path = HTML_OUT / f"{meta['file']}.html"
            html_path.write_text(html)
            page.goto(html_path.as_uri())
            pdf_path = OUT / f"{meta['file']}.pdf"
            page.pdf(
                path=str(pdf_path),
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template="<span></span>",
                footer_template=FOOTER.format(title=f"Book {meta['number']} &middot; {meta['title']}"),
                margin={"top": "16mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
                outline=True,
                tagged=True,
            )
            from pypdf import PdfReader
            n = len(PdfReader(str(pdf_path)).pages)
            words = len(re.findall(r"\w+", text))
            print(f"{meta['file']}.pdf  pages={n}  words={words}")
        browser.close()


if __name__ == "__main__":
    build(sys.argv[1:])
