# Rewrite rules (re-read after every context summary)

Goal: make the 35 books one connected course, built from scratch, with challenges and quizzes.

For EVERY chapter (src/<book>/<NN-*.md>, excluding 99-answers.md):
1. Opening bridge — `## Where we are` inserted right after the H1, before "## The problem":
   - 2–5 sentences: what the reader already knows (name the earlier chapter/book) and the exact gap this chapter fills; why it comes now.
   - "Ideas this chapter uses" bullet list: each prerequisite term explained in plain words in 1–2 sentences (recall if taught earlier; teach from zero if not). No analogies. Concrete facts/examples.
   - First chapter of each book: also a "How this book is built" list mapping its chapters to the ladder.
2. Checkpoint challenge — `!!! challenge "Checkpoint: ..."` inserted before a mid-chapter H2: a hands-on task with a concrete success criterion ("you are ready if...").
3. Closing hand-off — `## What comes next` inserted before the chapter summary box: what is still unsolved and which chapter/book solves it next.
4. Hard quiz — `!!! quiz "Quiz"` appended at the end: 5 questions, harder than recall (predict output, compute, find the bug, compare designs, explain why). Answers go to the book's `99-answers.md` (`# Answers to Checkpoints and Quizzes`), grouped by chapter, with reasoning.
Style: simple English, no analogies, real numbers/commands/code. Do not delete existing content.
Mechanics: write spec src -> REWRITE/specs/<book>.json, run `python3 REWRITE/apply.py <book>`, build, tick REWRITE/progress.md. Never re-apply a chapter already marked (apply.py refuses if "## Where we are" exists).
Final: `python3 REWRITE/check.py` must pass; rebuild all PDFs.

Spec file format (REWRITE/specs/<key>.md, key = folder prefix e.g. 00, 15a, 17):
=== 02-computers.md
--- bridge
markdown (bridge body; "Ideas this chapter uses:" bullets)
--- checkpoint: <exact H2 text to insert before> | <checkpoint title>
markdown
--- next
markdown
--- quiz
1. ...
--- answers
**Checkpoint.** ...
1. ...
Tools: `python3 view.py <key>` (compact view: H2s, new bold terms, summary), concepts.tsv (term -> book, chapter where first bolded).
Order: 00 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15a 15b 15c 16 ... 32.
"@end" as checkpoint target = before the summary/exercise box (for chapters without H2s).

## Part II book map (use these numbers in cross-references; verified 2026-12-12)
16 architecture, 17 OS, 18 Linux CLI, 19 networks, 20 DSA, 21 database internals,
22 distributed systems, 23 concurrency, 24 systems programming, 25 compilers (ch1 lexing/regex),
26 Java/JVM, 27 software design, 28 big data, 29 UI/UX, 30 math (ch4 linear algebra, ch6 number theory/crypto),
31 ML/DL, 32 Kubernetes & SRE (ch5 SLOs). build.py takes UPPERCASE keys for 15A/15B/15C.
