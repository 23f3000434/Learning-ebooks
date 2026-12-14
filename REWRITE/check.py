from common import *
bad = 0
for b in books():
    ans = (b / "99-answers.md")
    at = ans.read_text() if ans.exists() else ""
    for p in chapters(b):
        s = p.read_text(); title = s.split("\n",1)[0][2:].strip()
        miss = [k for k in ("\n## Where we are\n", "\n## What comes next\n", '!!! challenge "', '!!! quiz "') if k not in s]
        if f"## {title}\n" not in at: miss.append("answers")
        if miss: bad += 1; print(f"{b.name}/{p.name}: missing {miss}")
print("OK" if not bad else f"{bad} chapters incomplete")
