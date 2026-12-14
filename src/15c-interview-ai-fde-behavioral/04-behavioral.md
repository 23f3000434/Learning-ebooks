# Behavioral Interviews, Questions to Ask, and Offers

## Where we are

Chapter 3 covered coding. This final chapter covers behavioural interviews (the STAR method, building a story bank, common questions and what interviewers look for), questions to ask, the process end to end, offers and negotiation, and preparing in the final weeks. It draws on the collaboration and communication material of Books 12 and 14.

Ideas this chapter uses:

- **STAR**: Situation, Task, Action, Result, a structure for telling a work story clearly.
- **Story bank**: a set of prepared stories, each usable for several question types (conflict, failure, leadership, ambiguity).

## Why behavioral interviews matter

Companies hire people, not only coders. Behavioral rounds assess how you work: ownership, collaboration, communication, handling ambiguity and conflict, learning from mistakes, and judgment. For senior and customer-facing roles (FDE especially), these rounds often decide the outcome.

## The STAR method

Structure each answer as:

| Part | Content | Share of time |
|---|---|---|
| **Situation** | Context in one or two sentences | ~10% |
| **Task** | Your responsibility or goal | ~10% |
| **Action** | What **you** did, step by step, and why — decisions, trade-offs, how you worked with others | ~60% |
| **Result** | Outcome with numbers where possible, and what you learned | ~20% |

Use "I" for your actions (interviewers evaluate you, not the team), keep answers to about two minutes, and be ready for follow-ups ("What would you do differently?", "How did the other person react?").

### Example

*"Tell me about a time you solved a difficult technical problem."*

> **S**: In my campus events app, during the first big event registration, about 20 students got confirmed for an event that had only 150 seats.
> **T**: I was the only backend developer, and the next popular event opened in two days.
> **A**: I reproduced the bug with a test that fired 50 parallel registrations; it showed we counted registrations outside the transaction, so concurrent requests saw the same count. I compared options — a unique seat table, optimistic retries, or a row lock — and chose locking the event row inside the transaction because it was simplest and correct at our load. I added the concurrency test to CI, and I messaged the affected club coordinator the same day with the cause, the fix, and a proposal to move the extra students to a second session, which they accepted.
> **R**: The next event had 800 registrations in four minutes for 200 seats with zero overbooking. I learned to test concurrency for any limited resource, and I now write that test first.

## Build a story bank

Prepare 8–10 stories from projects, internships, college, part-time work or volunteering. Each story can answer several questions. Track them in a table:

| Story | Ownership | Conflict | Failure | Ambiguity | Leadership | Learning | Customer |
|---|---|---|---|---|---|---|---|
| Overbooking bug fix | ✓ | | ✓ | | | ✓ | ✓ |
| Disagreement on tech stack in team project | | ✓ | | | ✓ | | |
| Building a tool for the college office | ✓ | | | ✓ | | | ✓ |
| Missed deadline in internship | | | ✓ | | | ✓ | |

!!! challenge "Checkpoint: build a story bank"
    Write eight STAR stories from your projects or work (a failure, a conflict, a hard technical problem, a time you led, ambiguity, a mistake you fixed, feedback you received, a deadline). You are ready to continue if each story has a measurable result and states what you personally did ("I"), and you can tell each in under two minutes.

## Common questions and what interviewers look for

| Question | What they look for |
|---|---|
| Tell me about yourself | A 60–90 second narrative: background, what you build and enjoy, a highlight, why this role |
| Why this company / role? | Specific research; connection between their product or mission and your experience |
| A project you are proud of | Depth, your specific contribution, technical decisions, results |
| A time you disagreed with a teammate | Respectful disagreement, data over opinions, willingness to commit to a decision |
| A time you failed or made a mistake | Honest ownership, what you did to fix it, what changed afterwards — not a disguised strength |
| A time with unclear requirements | Asking questions, making assumptions explicit, delivering in small steps, getting feedback |
| A time you had to learn something quickly | Learning strategy, resourcefulness, result |
| A time you went beyond your responsibilities | Ownership, initiative, impact |
| A time you received critical feedback | Openness, specific changes you made |
| A time you had to prioritize competing tasks | Framework for prioritization, communication with stakeholders |
| A time you helped someone else succeed | Collaboration, mentoring, generosity |
| How do you use AI tools in your work? | Productive use with judgment: verification, security awareness, understanding of the code you ship |
| Where do you see yourself in a few years? | Growth that plausibly fits the role and company |

### Red flags to avoid

Blaming others; no clear personal contribution ("we did everything"); vague results; stories with no learning; speaking negatively about previous employers or teammates; answers that are too long without structure.

## Questions to ask your interviewers

Asking good questions shows interest and helps you decide. Pick two or three per interviewer:

- What does success look like in this role in the first three and six months?
- What are the biggest challenges the team is facing right now?
- How does the team decide what to build? How do engineers influence the roadmap?
- What does the code review and deployment process look like? How often do you ship?
- How are on-call and incidents handled?
- How do you support learning and growth for new engineers? Is there mentorship?
- How does the team use AI tools in development?
- For FDE roles: How are customer engagements staffed and how long do they last? How do field learnings reach the product team? How much travel is expected?

## The interview process end to end

1. **Applications**: tailor your CV to each role (relevant projects and skills first); one page for early career; quantify results; link to live projects and GitHub. Referrals greatly increase response rates — reach out to engineers with specific, respectful messages.
2. **Recruiter screen**: motivation, logistics, salary expectations (you may defer giving a number until you know more about the role and range).
3. **Technical screen**: coding or practical exercise.
4. **Onsite / final loop**: coding, system design, domain rounds, behavioral, sometimes a project presentation.
5. **Follow-up**: a short thank-you note; ask about the timeline.

## Offers and negotiation basics

- Understand the full package: base salary, bonus, equity (vesting schedule, valuation context), benefits, learning budget, notice period, location and remote policy.
- Research market ranges for the role, level and city from multiple sources.
- It is normal and professional to negotiate politely, based on data and competing offers; express enthusiasm while asking.
- Consider growth: the team, mentorship, scope and learning opportunities matter enormously early in your career.
- Get the final offer in writing before resigning from a current role.

## Preparing in the final weeks

| Week | Focus |
|---|---|
| 1–2 | Coding patterns daily; review Books 15A/15B for your track; write your story bank |
| 3–4 | Medium problems timed; two system design cases per week aloud; mock behavioral interviews |
| 5–6 | Full mock loops with peers; polish project presentations; company-specific research |
| Final days | Light review, rest, logistics; prepare questions for interviewers |

Rejections are normal, even for strong candidates — interviews are noisy. After each one, write down what went well and what to improve, then keep going.

## What comes next

Book 15C completes Part I: you have the core skills of a product engineer and are prepared for interviews. Part II (Books 16–32) goes deeper into computer science: computer architecture, operating systems, networks, compilers, algorithms, databases internals, distributed systems and more, starting with Book 16 on computer architecture.

!!! summary "Book 15C summary"
    You have model answers for AI engineering and agent questions, structured approaches to forward deployed engineering scenarios, the core coding patterns with twelve worked problems, and a complete approach to behavioral interviews with STAR stories, a story bank, questions to ask, and offer basics.

!!! summary "Final words for the library"
    You have reached the end of the Engineering Library: from how computers, networks and the web work (Book 00), through frontend and backend engineering, system design and performance, deployment and security, AI engineering and agents, professional practice and projects, forward deployed engineering, and interview preparation. The fundamentals will outlast every framework mentioned here. Keep building real things for real users, measure what you build, write down what you learn, and come back to these books whenever a concept feels shaky. Good luck — and enjoy the work.

!!! quiz "Quiz"
    1. What is wrong with this answer: "We had a tight deadline, so we all worked hard and delivered on time"?
    2. How should you answer "Tell me about a failure"?
    3. Name three good questions to ask an interviewer about the team.
    4. You receive an offer and have another interview in progress. What should you do?
    5. In the final week before interviews, what should you practise, and what should you stop doing?
