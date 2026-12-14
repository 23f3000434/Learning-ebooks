# Git and GitHub: Version Control

## Where we are

Chapter 9 gave you the terminal. Git is the first major tool you will drive from it. Every project in this library, and every team you join, uses Git to record changes, review them and deploy them. This chapter explains Git through its data model (snapshots linked to parents), because every command is easy once you know what it does to that model.

Ideas this chapter uses:

- **Hash**: a fixed-size fingerprint of data; Git names every commit by the hash of its contents (Chapter 3).
- **Terminal commands and files**: Git is a command-line program working on the files in a directory (Chapter 9).
- **Remote server**: GitHub, GitLab and Bitbucket host copies of repositories that you push to and pull from over HTTPS or SSH.

## The problem

Without version control:

- You break working code and cannot get the old version back.
- Files named `app_final_v2_REAL_final.js`.
- Two people edit the same file and one overwrites the other's work.
- Nobody knows who changed what, or why.

**Git** solves all of these. Every company uses it. Knowing Git well is non-negotiable.

## First principle: Git stores snapshots

Git saves **snapshots** of your whole project over time. Each snapshot is a **commit**. Each commit records:

- The full state of all tracked files (stored efficiently; unchanged files are not duplicated).
- Who made it, when, and a message saying why.
- A pointer to its **parent** commit(s).

Each commit has an ID that is a **hash** of its contents (like `a1b2c3d...`). Change anything and the hash changes. That makes history tamper-evident.

```text
  A ── B ── C ── D        <- main
```

Each letter is a commit; each points back to its parent. A **branch** is just a movable name pointing at a commit. `HEAD` is "where you are now".

## The three areas

```text
 Working directory   --git add-->   Staging area (index)   --git commit-->   Repository (history)
 (files you edit)                   (what goes in next commit)               (.git folder)
```

The staging area lets you choose exactly which changes go into a commit, so each commit can be one clean, logical change.

## Daily commands

```bash
git init                         # start a repository in this folder
git clone <url>                  # copy an existing repository

git status                       # what changed? (run this constantly)
git diff                         # unstaged changes line by line
git diff --staged                # staged changes

git add file.js                  # stage one file
git add -p                       # stage piece by piece (review each change!)
git commit -m "Add login form validation"

git log --oneline --graph        # history
git show <commit>                # what a commit changed
```

## Writing good commit messages

A commit message should explain **why**, not just what (the diff shows what).

```text
Fix double charge when user clicks Pay twice

The Pay button stayed enabled during the API call, so a second
click sent a second POST /payments. Disable the button while the
request is in flight and send an idempotency key so the server
ignores duplicates.
```

Many teams use **Conventional Commits**: `feat: add search`, `fix: handle empty cart`, `docs: update README`, `refactor:`, `test:`, `chore:`. It makes history readable and allows automatic changelogs.

## Branches

A **branch** lets you work on something without disturbing the main code.

```bash
git switch -c feature/login      # create and switch to a new branch
# ... work, add, commit ...
git switch main                  # go back to main
git branch                       # list branches
git branch -d feature/login      # delete a merged branch
```

```text
            E ── F            <- feature/login
           /
  A ── B ── C ── D            <- main
```

!!! challenge "Checkpoint: make history"
    Create a repository, make three commits on `main`, create a branch `feature`, make two commits there, then switch to `main` and make one more commit. Run `git log --oneline --graph --all`. You are ready to continue if you can point to the commit where the branches split and predict what the graph will look like after `git merge feature`.

## Merging and rebasing

To bring the feature into `main`:

**Merge** creates a merge commit joining the two histories:

```bash
git switch main
git merge feature/login
```

```text
            E ── F
           /      \
  A ── B ── C ── D ── M       <- main (M is the merge commit)
```

**Rebase** replays your feature commits on top of the latest main, making history a straight line:

```bash
git switch feature/login
git rebase main
```

```text
  A ── B ── C ── D ── E' ── F'     <- feature/login (E', F' are new copies)
```

!!! warning "Golden rule of rebasing"
    Never rebase commits that other people already have (pushed shared branches). Rebasing rewrites commit IDs; others' copies will conflict. Rebase your own local work freely.

## Merge conflicts

A **conflict** happens when both branches changed the same lines. Git cannot guess which is right, so it asks you:

```text
<<<<<<< HEAD
const timeout = 5000;
=======
const timeout = 10000;
>>>>>>> feature/login
```

To resolve: edit the file to the correct final version (delete the markers), then:

```bash
git add file.js
git commit            # (or: git rebase --continue during a rebase)
```

Conflicts are normal, not scary. Small, frequent merges keep them small.

## Remotes: GitHub, GitLab, Bitbucket

A **remote** is a copy of the repository on a server. **GitHub** is the most popular host; it adds pull requests, code review, issues, Actions (CI/CD), and more.

```bash
git remote add origin git@github.com:you/my-app.git
git push -u origin main          # upload main and track it
git push                         # upload new commits
git pull                         # download and merge others' commits
git fetch                        # download without merging
```

## Pull requests (PRs) and code review

The standard team workflow (**GitHub Flow**):

1. Create a branch from `main`.
2. Commit your work.
3. Push the branch and open a **Pull Request** (PR; GitLab calls it a Merge Request).
4. Automated checks (tests, lint, build) run in CI.
5. Teammates **review** the code and comment.
6. You fix issues and push more commits.
7. When approved and green, **merge** into `main`. `main` is deployed.

!!! tip "Small PRs"
    A PR of 50–300 lines gets a careful review in minutes. A PR of 3,000 lines gets "looks good to me" and hides bugs. Keep PRs small and focused.

## Undoing things

| Situation | Command |
|---|---|
| Discard unstaged changes in a file | `git restore file.js` |
| Unstage a file | `git restore --staged file.js` |
| Change the last commit message / add a forgotten file (not pushed yet) | `git commit --amend` |
| Undo a pushed commit safely (creates a new "reverse" commit) | `git revert <commit>` |
| Move branch back, keep changes in working dir | `git reset --soft HEAD~1` |
| Throw away commits and changes completely (dangerous) | `git reset --hard <commit>` |
| Save work temporarily | `git stash` / `git stash pop` |
| "I lost a commit!" | `git reflog` shows every place HEAD has been; you can recover almost anything |

## .gitignore

Some files must **never** be committed: dependencies (`node_modules/`), build output (`dist/`), logs, OS junk (`.DS_Store`), and above all **secrets** (`.env`).

```text
# .gitignore
node_modules/
dist/
.env
.env.*
!.env.example
*.log
.DS_Store
```

!!! danger "Committed a secret?"
    If you push an API key or password to GitHub, assume it is stolen within minutes — bots scan GitHub constantly. **Rotate the secret immediately** (create a new one, disable the old one). Deleting the commit is not enough; it lives in history and in clones. Use tools like `gitleaks` or GitHub secret scanning to catch this before it happens.

## Branching strategies

- **GitHub Flow / trunk-based development**: short-lived branches merged into `main` often (daily); `main` is always deployable; unfinished features are hidden behind **feature flags**. This is the modern default.
- **Git Flow**: long-lived `develop`, `release/*`, `hotfix/*` branches. Heavier; mostly used for software with versioned releases (mobile apps, libraries).

## Tags and releases

```bash
git tag v1.2.0
git push origin v1.2.0
```

Versions usually follow **Semantic Versioning**: `MAJOR.MINOR.PATCH`. Bump MAJOR for breaking changes, MINOR for new backward-compatible features, PATCH for bug fixes.

## What comes next

You can now track and share code. Before writing large amounts of it, you need a working setup and a method for finding bugs, because most of a developer's time goes into understanding why code does not do what was expected. Chapter 11 covers your tools and the debugging method.

!!! summary "Chapter summary"
    - Git stores snapshots (commits) linked to parents; branches are movable pointers.
    - Working directory → staging → repository. Use `git status` constantly and `git add -p` to review.
    - Write commit messages that explain why.
    - Merge joins histories; rebase makes it linear. Do not rebase shared history.
    - Conflicts are normal; resolve, add, continue.
    - Team flow: branch → PR → CI → review → merge → deploy. Keep PRs small.
    - Never commit secrets; if you do, rotate them.

!!! exercise "Exercises"
    1. Create a repo, make 3 commits, view them with `git log --oneline --graph`.
    2. Create two branches that change the same line differently. Merge them and resolve the conflict.
    3. Make a commit, then use `git reset --hard HEAD~1`, then recover it with `git reflog`.
    4. Push a project to GitHub and open a PR from a feature branch to main (you can review your own PR).

!!! quiz "Quiz"
    1. A bad commit has been pushed to the shared `main` branch. Compare `git reset --hard HEAD~1` followed by a force push with `git revert HEAD`. Which should you use, and why?
    2. You committed `.env` containing an API key, pushed it, and deleted the file in the next commit. Is the key safe? What must you do?
    3. You rebase your branch `feature`, which your teammate has also pulled and committed on. What happens when they try to push, and why?
    4. A library is at version 2.4.1. What is the next version for (a) a bug fix, (b) a new backward-compatible function, (c) removing a function?
    5. A bug appeared somewhere in the last 1,000 commits. With `git bisect`, at most how many commits must you test? Show the reasoning.
