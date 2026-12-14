# Communication, Stakeholders and Delivery

## Where we are

Chapters 2–4 covered discovery, integration and delivery. This chapter covers the part that decides whether customers trust and adopt the work: knowing your audience, clear writing, demos, workshops, managing scope and saying no, and handling escalations. It extends the team practices of Book 12, Chapter 6 to customer relationships.

Ideas this chapter uses:

- **Bottom line up front (BLUF)**: stating the conclusion or request first, then details.
- **Decision log**: a written record of decisions, who made them and why.
- **Escalation**: raising an issue to more senior people when it cannot be resolved at the current level.

## The problem

An FDE's technical work only creates value if people understand it, trust it and use it. Projects fail when executives hear only about problems at the end, when users feel the system is forced on them, when scope grows silently, or when the product team never learns what customers needed. Communication is not a soft extra for FDEs; it is half the job.

## First principle: reduce surprises — make progress, risks and decisions visible to the right people at the right level of detail

## Know your audience

| Audience | Wants | Give them |
|---|---|---|
| **Executive sponsor** | Outcome, risk, timeline, decisions needed | One-page updates, numbers, clear asks |
| **End users** | Will this make my work easier? | Demos on their own cases, training, a way to give feedback |
| **Customer IT / security** | Is it safe, supportable, compliant? | Architecture, data flows, runbooks, precise answers |
| **Your product team** | What should we build? | Patterns across customers, evidence, prioritized requests |
| **Your sales / account team** | Is the customer happy? Expansion? | Health status, risks, opportunities |

Translate between them: "Retrieval recall improved from 78% to 92%" for engineers becomes "the assistant now finds the right policy section for 9 out of 10 questions, up from 8" for executives.

## Writing

Most FDE communication is written. Good writing scales across time zones and people.

### The weekly status update

```markdown
**Claims Intake Pilot — Week 4 status** (Green 🟢)

**Summary:** Pilot started Monday with 10 analysts. Median handling time 4.1 min (target ≤ 4.5, baseline 9.0).

**Progress**
- Live for motor claims; 1,240 claims processed
- Routing suggestions accepted 91% (target 90%)

**Risks / issues**
- Scanned claims from 2 branches are low resolution → 3 fields under 90% accuracy.
  Mitigation: asked branch ops to raise scanner DPI (owner: R. Iyer, due Fri)

**Decisions needed**
- Approve extending the pilot to health claims in phase 2 (adds 3 weeks) — by next Wednesday

**Next week**
- Fix low-resolution handling; analyst feedback session; draft rollout plan
```

Principles: lead with the conclusion (status and key number); be specific; name owners and dates; separate facts from proposals; keep it short.

### Other documents

- **Design docs** for significant technical decisions (Book 12, Chapter 1), written for the customer's architects.
- **Runbooks and handover docs** so the customer can operate without you.
- **Field reports** to your product team: problem, how many customers, workaround used, proposed product change, evidence.

## Demos

Demos build belief and get feedback. Make them count:

1. **Start with the user's problem** in their words and numbers.
2. **Use their real data** (with permission), not generic samples.
3. **Show the workflow end to end**, including how a human reviews and corrects.
4. **Show a failure case and how it is handled** — this builds more trust than a perfect run.
5. **Rehearse; have a backup** (recorded video, screenshots) for when the network fails.
6. **End with a clear next step** and ask for feedback.

## Meetings and workshops

- Always have an agenda and desired outcome; send notes with decisions and action items within 24 hours.
- Run discovery workshops with exercises: map the current workflow on a whiteboard, mark pain points, vote on priorities.
- Make decisions explicit: "So we agree: phase 1 excludes handwritten notes. I'll note that in the brief."

!!! challenge "Checkpoint: a weekly status update"
    Write a weekly status update for an executive (at most 150 words) for a project that is behind schedule because of delayed data access: status, impact on the date, what you need from them, and next steps. You are ready to continue if the first two sentences contain the status and the specific request.

## Managing scope and saying no

New requests arrive constantly. Handle them without damaging the relationship:

```text
"That's a great idea, and I can see why the team wants it. Adding PDF exports would take
about a week, which would push the pilot start from the 10th to the 17th. Would you like
to swap it for the batch upload feature, or add it to phase 2?"
```

- Acknowledge the request and the reason.
- Give the cost (time, risk) honestly.
- Offer options (swap, defer, reduce scope); let the sponsor decide.
- Record the decision.

## Handling escalations and bad news

When something goes wrong — an outage, a data error, a missed deadline:

1. **Tell the right people quickly**, before they find out themselves.
2. **State facts**: what happened, impact, what you are doing now.
3. **Take ownership** without blaming the customer's team or your colleagues.
4. **Give a plan and the next update time** — and keep it.
5. **Follow up** with a written summary and prevention steps.

```text
"This morning's sync wrote 312 claims to the wrong queue between 9:10 and 9:55 because the
ERP export changed a date format. We paused the sync at 10:02, moved the claims to the
correct queues by 10:40, and verified with your team lead. We've added a schema check that
stops the sync on unexpected formats. I'll send a full write-up by 5 pm."
```

## Building trust

- Do what you say you will do, when you said you would.
- Be honest about limitations of your product and of AI; customers remember who told them the truth.
- Respect their constraints and colleagues; their IT team is your ally, not an obstacle.
- Learn their business; use their vocabulary.
- Protect their data like your own; follow every security rule even when inconvenient.

## Being the voice of the customer inside your company

FDEs see patterns no one else sees. Turn them into product improvements:

- Track recurring needs across customers (connectors, permissions models, missing features).
- Write field reports with evidence and impact; propose solutions, not just complaints.
- Build reusable assets: templates, connectors, eval sets, deployment modules — and push generally useful ones into the product.

## What comes next

The final chapter brings everything together: the portable technical core, reusable assets, debugging in customer environments, case studies, and preparing for FDE interviews.

!!! summary "Chapter summary"
    - Communication is half the FDE job: reduce surprises; tailor detail to the audience; translate technical results into outcomes.
    - Write concise weekly status updates with status, numbers, risks with owners, decisions needed and next steps.
    - Demo real workflows on real data, including failure handling; end with next steps.
    - Manage scope by giving honest costs and options; let sponsors decide; record decisions.
    - Escalate bad news fast with facts, ownership, a plan and follow-up.
    - Build trust through reliability and honesty; carry customer learnings back into the product.

!!! exercise "Exercises"
    1. Write a weekly status update for one of your projects as if a non-technical sponsor funded it.
    2. Record a 5-minute demo of a project for a non-technical audience, including one failure case. Watch it and improve.
    3. Role-play a scope-creep conversation with a friend playing a demanding customer.

!!! quiz "Quiz"
    1. Rewrite for an executive: "We had some issues with the API and the data pipeline is still being worked on but we think it will be fine."
    2. A customer requests a new feature in week 5 of a 6-week project. Describe how you respond.
    3. What makes a demo convincing to business stakeholders?
    4. A customer's manager complains to your VP about slow progress. What do you do first?
    5. Why keep a decision log in customer projects?
