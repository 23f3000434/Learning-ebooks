# Discovery, Problem Framing and Scoping

## Where we are

Chapter 1 described the role. This chapter covers its first and most important step: discovering the real problem. It covers who to talk to, the questions that reveal workflow and cost, writing a problem statement, choosing what to build first, validating feasibility early with real data, and scoping a statement of work. It applies the planning ideas from Book 12, Chapter 1 to customer environments.

Ideas this chapter uses:

- **Workflow**: the sequence of steps people follow to do a task, with the time, tools and handoffs involved.
- **Feasibility spike**: a short experiment on real data to test whether an approach can work before committing.
- **Statement of work**: a written agreement of scope, deliverables, timeline and acceptance criteria.

## The problem

Customers rarely arrive with a clear specification. They say "we want to use AI for customer service" or "our data is a mess, can your platform help?". If you start building immediately, you will build the wrong thing. If you spend months on requirements, momentum dies. The FDE's first job is to find a problem that is **valuable, feasible and measurable**, and scope a first project that proves value quickly.

## First principle: understand the workflow and the money before you touch the technology

Ask: what do people do today, step by step, what does it cost, and what would change if it were better?

## Discovery: who to talk to

| Stakeholder | What they care about | What you learn |
|---|---|---|
| **Executive sponsor** | Business outcome, cost, risk, timeline | Why this project matters; how success will be judged |
| **End users** (analysts, agents, operators) | Their daily work being easier | The real workflow, edge cases, workarounds |
| **IT / platform team** | Security, integration effort, maintenance | Systems, access, constraints, approval processes |
| **Security and compliance** | Data protection, regulation, risk | Requirements for data flows, hosting, retention |
| **Data owners** | Data quality and access | Where data lives, how good it is, who can approve access |

Map them: who decides, who influences, who will use it, who can block it.

## Discovery questions

**Workflow**

- Walk me through the last time you did this task. What did you open first? What did you do next?
- Where do you get stuck or wait? Which cases are hardest? What happens when something is wrong?
- What tools, spreadsheets and systems are involved? What do you copy between them?

**Value**

- How many times a day/week does this happen? How long does each take? How many people do it?
- What does an error cost (money, customer churn, compliance risk)?
- If this were solved, what would you do with the time?

**Constraints**

- What data can and cannot leave your environment? Which regulations apply?
- Which systems would we need to connect to? Who owns them?
- What has been tried before, and why did it fail?

**Success**

- How will you know in three months that this worked? Which number moves?

Listen more than you talk. **Watch users do the work** whenever possible ("shadowing") — what people say they do and what they actually do often differ.

## From discovery to a problem statement

Turn notes into a crisp statement:

```text
Today, 40 claims analysts manually read ~1,200 incoming insurance claim documents per day,
re-typing 25 fields into the claims system (avg 9 minutes per claim) and routing each to one
of 6 queues. Errors in routing (~7%) cause average delays of 3 days.

Goal: extract fields and propose routing automatically, with analysts reviewing instead of
typing, to cut handling time by 50% and routing errors below 2%, without sending data outside
the company's cloud region.
```

!!! challenge "Checkpoint: a problem statement"
    Write a one-paragraph problem statement for the example from Chapter 1's checkpoint: who, what task, current cost in time or money, the root cause, and how success will be measured. You are ready to continue if the statement does not mention any technology.

## Choosing what to build first

Score candidate use cases:

| Criterion | Questions |
|---|---|
| **Value** | How much time, money or risk? How many users? |
| **Feasibility** | Is the data accessible and good enough? Can current technology do it (try it on real examples)? |
| **Measurability** | Is there a clear baseline and metric? |
| **Time to value** | Can a first version be live in weeks, not quarters? |
| **Risk** | What happens when it is wrong? Can humans review? |
| **Sponsorship** | Is there an executive who wants it and users willing to try it? |

Prefer a use case with **high value, high feasibility and a human-review safety net** as the first project. Success builds trust for more ambitious work.

## Validate feasibility early

Before committing, spend one to three days on a **spike with real data**: take 30–50 real examples, try the approach (for AI: a prompt with a few examples; for integrations: actually call the API), and measure. This prevents promising something the data cannot support.

```text
Spike result (claims extraction):
- 50 real claim PDFs, 25 fields each
- 21 fields extracted correctly in ≥ 95% of cases
- 4 fields (handwritten notes, policy sub-codes) below 70% → keep manual in phase 1
- Routing suggestion correct in 88% vs analysts' historical 93% → needs more context (policy data)
Recommendation: phase 1 = 21 fields + routing suggestion shown to analyst; phase 2 = connect policy DB
```

## Scoping a pilot

Write a one- or two-page **project brief** (sometimes formalized into a statement of work):

```markdown
# Pilot: Claims intake assistant

## Objective
Reduce manual claim intake time by 50% for the motor claims team.

## Scope (in)
- Extract 21 fields from PDF/scanned motor claims; suggest routing queue
- Analyst review UI; corrections saved for evaluation
- Integration: read from the intake mailbox; write approved fields to the claims API

## Scope (out)
- Handwritten notes, health claims, automatic approval without review

## Success criteria
- Median handling time ≤ 4.5 min (baseline 9 min) over 2 weeks with 10 analysts
- Field accuracy ≥ 97% after review; routing suggestion accepted ≥ 90%

## Timeline
Week 1 access & security review · Weeks 2–4 build · Weeks 5–6 pilot · Week 7 results review

## Responsibilities
Customer: data access, 10 pilot users, claims API credentials, security reviewer
Us: build, deploy in customer's cloud account, training, weekly status

## Risks
Security approval delays; scan quality; claims API rate limits
```

Agree on it in writing with the sponsor. It is your defense against scope creep and your yardstick at the end.

## Managing expectations

- **Under-promise, over-deliver**: commit to what the spike proved; present the rest as possibilities.
- **Make trade-offs explicit**: "We can include health claims, but that adds three weeks and needs a medical coding expert."
- **Show progress weekly** with working software on real data, not slides.
- **Bad news early**: if data access is blocked or accuracy is lower than expected, say so immediately with options.

## Common mistakes

| Mistake | Better |
|---|---|
| Building what the loudest person asked for | Understand the workflow and the value; align with the sponsor |
| Trusting a demo on clean sample data | Spike on real, messy data |
| Vague success ("make claims faster") | Baseline and target numbers |
| Boiling the ocean in phase 1 | Narrow, high-value, reviewable scope |
| Agreeing to every new request | Log it, estimate it, trade it against the plan |

## What comes next

With the problem framed and scoped, the build begins inside the customer's environment, which brings identity systems, legacy integrations, messy data and security reviews. Chapter 3 covers enterprise integrations and deployment environments.

!!! summary "Chapter summary"
    - Understand workflows, value and constraints before technology; talk to sponsors, users, IT, security and data owners.
    - Ask concrete questions about the last time the task was done; shadow users.
    - Write a crisp problem statement with numbers; choose first use cases by value, feasibility, measurability, time to value, risk and sponsorship.
    - Validate feasibility with a spike on real data; scope a pilot with explicit in/out scope, success criteria, timeline and responsibilities.
    - Manage expectations with honest promises, explicit trade-offs, weekly demos and early bad news.

!!! exercise "Exercises"
    1. Choose an office in your college or a small business. Interview someone about a repetitive task using the discovery questions and write a problem statement with numbers.
    2. Run a one-day feasibility spike on 30 real examples (with permission) and write a spike result like the one above.
    3. Write a pilot brief for it with success criteria.

!!! quiz "Quiz"
    1. Why should you interview the people who do the work, not only the managers who requested the project?
    2. Turn this into a measurable success criterion: "Make invoice processing faster."
    3. Two candidate first projects: one saves 200 hours a month with moderate risk; one saves 30 hours with very low risk and builds trust. When would you pick the second?
    4. What should a feasibility spike on customer data check before you commit to an AI extraction approach?
    5. Give three items a statement of work must include to avoid scope disputes.
