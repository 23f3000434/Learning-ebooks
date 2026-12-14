"""Apply REWRITE/specs/<book>.md to the book's chapters. Usage: python3 apply.py 17"""
import re, sys
from common import *
FIELDS = ("bridge", "checkpoint", "next", "quiz", "answers")
def parse(spec):
    out, cur, field = {}, None, None
    for line in spec.splitlines():
        m = re.match(r"^=== (\S+\.md)\s*$", line)
        if m: cur = out.setdefault(m.group(1), {}); field = None; continue
        m = re.match(r"^--- (bridge|checkpoint|next|quiz|answers)(?::\s*(.*))?$", line)
        if m:
            field = m.group(1); cur[field] = []
            if field == "checkpoint":
                before, _, title = (m.group(2) or "").partition(" | ")
                cur["cp_before"], cur["cp_title"] = before.strip(), title.strip()
            continue
        if field: cur[field].append(line)
    for c in out.values():
        for f in FIELDS:
            if f in c: c[f] = "\n".join(c[f]).strip("\n")
    return out
def indent(t): return "\n".join(("    " + l) if l.strip() else "" for l in t.splitlines())
def apply_chapter(path, c):
    s = path.read_text()
    if "\n## Where we are\n" in s: return "skip (already done)"
    for f in FIELDS: assert c.get(f), f"{path.name}: missing {f}"
    lines = s.split("\n")
    assert lines[0].startswith("# "), path
    # checkpoint before an H2
    if c["cp_before"] == "@end":
        i = len(lines)
        for pat in ('!!! summary', '!!! exercise'):
            js = [k for k, l in enumerate(lines) if l.startswith(pat)]
            if js: i = js[0]; break
    else:
        target = "## " + c["cp_before"]
        idx = [i for i, l in enumerate(lines) if l.strip() == target]
        if not idx: idx = [i for i, l in enumerate(lines) if l.startswith(target)]
        assert idx, f"{path.name}: heading not found: {target!r}"
        i = idx[0]
    lines[i:i] = [f'!!! challenge "Checkpoint: {c["cp_title"]}"', indent(c["checkpoint"]), ""]
    # next before chapter summary
    j = None
    for pat in ('!!! summary "Chapter summary"', "!!! summary", "!!! exercise"):
        js = [k for k, l in enumerate(lines) if l.startswith(pat)]
        if js: j = js[0]; break
    nxt = ["## What comes next", "", c["next"], ""]
    if j is None: lines += [""] + nxt
    else: lines[j:j] = nxt
    # bridge after H1
    lines[1:1] = ["", "## Where we are", "", c["bridge"]]
    s = "\n".join(lines).rstrip() + "\n\n" + '!!! quiz "Quiz"\n' + indent(c["quiz"]) + "\n"
    path.write_text(s)
    return "done"
def main(key):
    book = book_dir(key)
    spec = parse((Path(__file__).parent / "specs" / f"{key}.md").read_text())
    names = [p.name for p in chapters(book)]
    missing = [n for n in names if n not in spec]; extra = [n for n in spec if n not in names]
    assert not extra, f"spec names not in book: {extra}"
    for p in chapters(book):
        if p.name in spec: print(p.name, apply_chapter(p, spec[p.name]))
    # answers file, regenerated from spec in chapter order
    parts = ["# Answers to Checkpoints and Quizzes", "",
             "Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.", ""]
    for p in chapters(book):
        if p.name not in spec: continue
        title = p.read_text().split("\n", 1)[0][2:].strip()
        parts += [f"## {title}", "", spec[p.name]["answers"], ""]
    (book / "99-answers.md").write_text("\n".join(parts))
    prog = Path(__file__).parent / "progress.md"; t = prog.read_text()
    for p in chapters(book):
        if "\n## Where we are\n" in p.read_text():
            t = t.replace(f"- [ ] {book.name}/{p.name}", f"- [x] {book.name}/{p.name}")
    prog.write_text(t)
    if missing: print("NOT IN SPEC (still to do):", missing)
if __name__ == "__main__": main(sys.argv[1])
