# Product Quality, Team Habits and Checklists

## Where we are

Chapters 1–5 covered the lifecycle of a project. This chapter covers the qualities that cut across it and the habits that keep them good over time: accessibility from the start (Book 02, Chapter 8), performance budgets (Book 04), privacy and analytics, UX writing and states, technical debt, working in a team, responsible use of AI tools, and checklists for each stage.

Ideas this chapter uses:

- **Performance budget**: a limit on size or speed checked automatically (Book 04, Chapter 2).
- **Technical debt**: shortcuts that make future changes slower, which must be tracked and paid down deliberately.
- **Checklist**: a short list of checks run at a specific moment (before merge, before release) to prevent known mistakes.

## The problem

Technical correctness is not enough. Users judge your project by whether it is fast, accessible, understandable and trustworthy. Teams succeed or fail on communication, focus and how they handle technical debt. This chapter collects the habits and checklists that experienced engineers apply on every project.

## First principle: quality is a habit applied continuously, not a phase at the end

## Accessibility from the start

Accessibility is a legal requirement in many places and makes products better for everyone.

- Semantic HTML first (buttons are `<button>`, links are `<a>`, forms have labels).
- Full keyboard support with visible focus; logical focus order; no keyboard traps.
- Sufficient color contrast (WCAG AA: 4.5:1 for normal text); do not rely on color alone.
- Alt text for meaningful images; captions for video.
- Announce dynamic changes (ARIA live regions) and manage focus in dialogs.
- Test with axe (automated, in CI), keyboard only, and a screen reader (VoiceOver, NVDA) for key flows.

## Performance budgets

Set budgets and check them in CI (Book 04):

```text
LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1 at the 75th percentile on mobile
JS shipped on landing page ≤ 170 KB compressed
API p95 ≤ 300 ms for core endpoints
```

Measure real-user metrics in production, not only lab scores on your fast laptop.

## Privacy and analytics

- Collect only the data you need; state why in a privacy notice; get consent where the law requires it (GDPR, India's DPDP Act).
- Prefer privacy-friendly analytics; avoid sending personal data to third parties without need.
- Let users export and delete their data; define retention periods.
- Track product metrics that matter (activation, retention, task success), not vanity numbers.

## UX writing and states

Every screen has more states than the happy path. For each feature, design:

| State | Example |
|---|---|
| Empty | "No events yet. Create your first event" with a button |
| Loading | Skeletons rather than spinners for content areas |
| Partial / error | Clear message, what the user can do, retry button; never a raw stack trace |
| Success | Confirmation with next step |
| Permission denied | Explain why and how to get access |
| Offline / slow network | Graceful degradation, queued actions where it matters |

Write clear, specific, human messages: "This event is full. Join the waitlist?" beats "Error 409".

!!! challenge "Checkpoint: a team checklist"
    Write a pre-release checklist of at most 12 items for one of your projects, covering tests, migrations, accessibility, performance, security, observability and rollback. Use it on your next release. You are ready to continue if every item is a yes/no check and at least one item caught something real.

## Technical debt

Debt is not always bad — taking a shortcut to learn quickly can be the right call — but it must be **visible and managed**.

- Record debt as issues with the cost of leaving it ("adds ~1 day to every payments change").
- Reserve regular capacity (for example 10–20% of each cycle) for paying it down.
- Pay debt where you are working (Boy Scout rule) and where it hurts most (frequently changed code).
- Avoid "big rewrite" fantasies; refactor incrementally (strangler pattern for large replacements).

## Working in a team

- **Write things down**: decisions, plans, meeting outcomes. Async writing scales better than meetings.
- **Communicate early**: say when you are blocked or a task is bigger than expected — the day you know, not at the deadline.
- **Make work visible**: updated issues, draft PRs, short daily updates.
- **Ask good questions**: what you are trying to do, what you tried, what happened, what you expected (with logs). Time-box being stuck (for example 30–60 minutes) before asking.
- **Estimate honestly** with ranges and assumptions; update estimates when you learn more.
- **Own outcomes**: follow your feature into production; check the metrics and errors after release.
- **Share knowledge**: pair, write docs, present what you learned, review generously.

## Using AI tools responsibly in projects

- Use AI agents for scaffolding, tests, refactors, documentation and exploration; review everything (Book 11).
- Keep project instructions files current so agents follow your conventions.
- Never paste secrets, customer data or confidential code into tools your organization has not approved.
- Respect licenses: check that generated or copied code does not violate them.

## Checklists

### Before starting a project

- [ ] Problem, users, success metrics and non-goals written down
- [ ] MVP scope (MoSCoW) agreed
- [ ] Design doc for anything over a few days; ADRs for big decisions
- [ ] Repository with README, license, `.gitignore`, `.editorconfig`, formatter, linter, type checking
- [ ] CI running checks on every PR; branch protection on main
- [ ] Walking skeleton deployed

### Before merging a PR

- [ ] Small and focused; description explains what, why, how tested
- [ ] Tests for new behavior and for the bug being fixed
- [ ] Authorization and validation for every new endpoint
- [ ] No secrets, debug code or commented-out code
- [ ] Migrations backward compatible; feature flag if risky
- [ ] Docs, `.env.example` and changelog updated if needed

### Before launching

- [ ] Critical journeys covered by E2E tests; load test for expected peak
- [ ] Accessibility checks (axe, keyboard, screen reader on key flows)
- [ ] Performance budgets met on a mid-range phone
- [ ] Security baseline (HTTPS, headers, rate limits, secrets, dependency audit)
- [ ] Error tracking, logs, metrics, uptime checks, alerts to a real person
- [ ] Backups enabled and a restore tested
- [ ] Privacy notice, terms, cookie consent where needed
- [ ] Billing alerts; cost per user estimated
- [ ] Rollback plan; runbooks for likely issues
- [ ] Support channel and feedback mechanism for users

### After launching

- [ ] Watch errors and metrics closely for the first days
- [ ] Talk to users; collect feedback
- [ ] Write down what you learned; prioritize the next iteration
- [ ] Remove launched feature flags; pay down launch shortcuts

## What comes next

Book 12 is complete. You know how to take a project from idea to production and keep it healthy. Book 13 puts this into practice with twelve guided projects, from a portfolio site to a production platform and AI agents.

!!! summary "Book 12 summary"
    You can take a project from idea to production like a professional: define the problem and an MVP, write design docs and ADRs, choose boring technology, and build a walking skeleton; write readable, well-structured code with strict types, automated formatting and linting; collaborate through trunk-based development, small PRs and kind, rigorous code review; test behavior at the right levels with fast, deterministic suites; manage configuration, migrations, flags and releases; operate with observability, incident response and tested backups; and keep accessibility, performance, privacy, technical debt and team communication healthy, using checklists at each stage. Next: **Book 13 — Projects: Beginner to Production**, where you apply everything.

!!! exercise "Exercises"
    1. Run the "before launching" checklist on your best project and fix every unchecked item you can.
    2. Write a one-page postmortem for a bug or outage you experienced (real or in a project), in blameless format.
    3. Create a project template repository with your preferred setup (formatter, linter, CI, PR template, README skeleton, CLAUDE.md) to start future projects in minutes.

!!! quiz "Quiz"
    1. Why is adding accessibility at the end of a project more expensive than building it in from the start?
    2. Which UI states must every data-driven screen handle?
    3. How do you decide whether to pay down a piece of technical debt now?
    4. An analytics script sends users' email addresses in event properties. What privacy principles does this break, and what should be sent?
    5. Give two rules for using AI coding tools responsibly in a team project.
