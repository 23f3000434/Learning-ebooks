import re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
def books():
    return sorted(p for p in SRC.iterdir() if (p / "book.json").exists())
def chapters(book):
    return sorted(p for p in book.glob("*.md") if not p.name.startswith("99-"))
def book_dir(key):
    m = [b for b in books() if b.name.split("-")[0] == key.lower()]
    assert len(m) == 1, key
    return m[0]
