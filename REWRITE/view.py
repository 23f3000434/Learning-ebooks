"""Compact view of a book for writing its spec. Usage: python3 view.py 17"""
import re, sys
from common import *
BOLD = re.compile(r"\*\*([^*\n]{2,40}?)\*\*")
def strip_code(s): return re.sub(r"```.*?```", "", s, flags=re.S)
def concept_map():
    first = {}
    for b in books():
        for p in chapters(b):
            for t in BOLD.findall(strip_code(p.read_text())):
                k = t.strip().lower().rstrip(":.")
                if len(k) > 2 and not k[0].isdigit(): first.setdefault(k, (b.name.split("-")[0], p.name[:2]))
    return first
if __name__ == "__main__":
    first = concept_map()
    if sys.argv[1] == "map":
        with open("concepts.tsv","w") as f:
            for k,(b,c) in first.items(): f.write(f"{k}\t{b}\t{c}\n")
        print(len(first), "concepts"); sys.exit()
    book = book_dir(sys.argv[1]); bk = book.name.split("-")[0]
    for p in chapters(book):
        s = p.read_text(); body = strip_code(s)
        print(f"\n=== {p.name} | {s.splitlines()[0]}")
        print("H2:", " / ".join(l[3:] for l in s.splitlines() if l.startswith("## ")))
        new = sorted({t for t in BOLD.findall(body) if first.get(t.strip().lower().rstrip(':.'))==(bk,p.name[:2])})
        print("NEW:", ", ".join(new)[:700])
        m = re.search(r'!!! summary "Chapter summary"\n((?:    .*\n|\n)+)', s)
        if m: print("SUM:", " ".join(m.group(1).split())[:900])
