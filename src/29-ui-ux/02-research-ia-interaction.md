# User Research, Information Architecture and Interaction Design

## The problem

A team spends a quarter building an advanced reporting feature that customers requested. Usage after launch: 3% of accounts. Interviews afterwards show that users wanted one specific number emailed to them every Monday, not a reporting tool. Another team ships a navigation menu organized by internal department names ("Fulfilment Ops", "Merchant Success"), and users cannot find anything. Both failures come from designing without evidence about users. Research and structure decide **what** to build and **where** things go, before the visual design decides how it looks.

## First principle: learn what users actually do and need through direct observation and testing with real people, structure content in the users' own terms, and design flows around their goals rather than around the system's internal structure

## Research methods

| Method | Answers | Effort |
|---|---|---|
| **User interviews** | Goals, context, current workflow, pain points, vocabulary | 5–10 interviews of 30–60 min per segment |
| **Contextual inquiry** | How work really happens in the user's environment (workarounds, spreadsheets, sticky notes) | Hours on site or screen-sharing |
| **Usability testing** | Can people complete specific tasks with this design? Where do they fail? | 5 participants per round finds most major issues |
| **Surveys** | How common is a need or problem across many users? | Quick to send; hard to write well |
| **Analytics and session data** | What users actually do at scale; where they drop off | Needs instrumentation (Chapter 6) |
| **Card sorting / tree testing** | How users group and find content (information architecture) | Online tools (Optimal Workshop, Maze) |
| **A/B testing** | Which variant performs better on a metric | Needs traffic and statistical care (Chapter 6) |
| **Support tickets, sales calls, reviews** | Recurring problems in users' own words | Free and continuously available |

The two dimensions to balance are **qualitative** methods (why, how) against **quantitative** ones (how many, how much), and **what people say** against **what people do**. People are poor at predicting their own future behaviour and at explaining their past choices, so prefer observing behaviour.

### Interviewing well

- Ask about **specific past behaviour**, not hypothetical futures. Ask "Tell me about the last time you reconciled payouts. What did you do first?", not "Would you use a feature that...?"
- Ask open questions ("How do you...", "What happened next?") and follow up with "why".
- Do not pitch, lead or defend the product. Silence gets more information than prompts.
- Write down exact quotes and the **user's vocabulary**. It becomes your labels.
- *The Mom Test* (Rob Fitzpatrick) summarizes the approach: talk about their life, not your idea; ask about specifics in the past; listen more than you talk.

### Usability testing

Give participants realistic **tasks** without telling them how ("You want to change the delivery address for tomorrow's order. Show me how you'd do it."). Ask them to **think aloud**, then observe and do not help.

- Five participants per round find most of the major problems (Nielsen and Landauer's model). After fixing them, test again with five more. Several small rounds beat one large one.
- Test early, with paper sketches or clickable Figma prototypes. Changing a prototype costs minutes, while changing shipped code costs weeks.
- Measure task success rate, time on task, errors, and a short satisfaction questionnaire such as the **SUS** (System Usability Scale: 10 questions scored 0–100, with about 68 as the average).
- Remote unmoderated tools (Maze, UserTesting, Lyssna) scale testing. Moderated sessions give richer insight.

### Turning research into decisions

- **Personas** summarize user segments by their goals, context and behaviours, not by demographics alone. They are useful only if they are grounded in research and actually used in decisions.
- **Jobs to be done** (JTBD) frames needs as the progress a user is trying to make: "When a payout is short, I want to find which orders caused it, so I can dispute the fees before the deadline." It is independent of any solution.
- **Journey maps** lay out the stages of an experience with the user's actions, thoughts, emotions and pain points at each stage, and reveal where to invest.
- **Opportunity solution trees** (Teresa Torres) connect a desired outcome to opportunities, meaning user needs and pain points, then to candidate solutions and to experiments that test them. They keep teams from jumping straight to features.

## Information architecture

**Information architecture** (IA) is the structure, organization and labelling of content and features, so that users can find what they need and understand where they are.

### Organization schemes

| Scheme | Example |
|---|---|
| By task | "Send money", "Pay bills", "Request money" |
| By object / entity | Orders, Customers, Products, Reports |
| By audience | "For merchants", "For delivery partners" |
| Alphabetical, chronological, geographical | Directories, timelines, store locators |

Most products are organized by **objects** in navigation, with **tasks** as actions on those objects (the object-oriented UX approach). Avoid organizing by internal team or system structure. Users do not know or care which department owns refunds.

### Navigation patterns

- **Global navigation**: top bar or sidebar with 5–9 main areas. Bottom tab bar on mobile with 3–5 items.
- **Local navigation**: tabs or sub-navigation within an area.
- **Breadcrumbs** for deep hierarchies.
- **Search**, essential beyond a few dozen pages. A **command palette** (`Cmd+K`) for power users of complex apps such as Linear, GitHub, Vercel and Slack.
- **Contextual links**: related items and next steps.

Every screen should answer three questions: **Where am I? What can I do here? Where can I go next?** Show the current location in the navigation, use descriptive page titles, and keep URLs meaningful and shareable (Book 03).

### Card sorting and tree testing

- **Open card sorting**: participants group content items (written on cards) and name the groups. This reveals users' mental categories and vocabulary.
- **Closed card sorting**: participants sort items into predefined categories, to validate a structure.
- **Tree testing**: participants find items in a text-only version of the navigation hierarchy ("Where would you go to change your GST number?"). It measures findability without visual design affecting the result. A success rate below ~70% on key tasks signals an IA problem.

### Labelling

Use the users' words from research. Make labels specific ("Payouts", not "Finance"). Be consistent: one concept, one name everywhere, in navigation, headings, buttons, emails and API documentation. Write labels for scanning by putting the distinctive word first.

## Interaction design

Interaction design defines how users accomplish tasks: flows, states, transitions and responses.

### User flows

Map each key task as a flow before designing screens. List the entry points, the steps, the decisions, the error and edge paths, and the exits.

```text
Entry: "Add payment method" from checkout or settings
 → choose method (card | UPI | netbanking)
   card → enter details → [validation errors inline]
        → 3-D Secure challenge (external) → success | failure (retry, choose other method)
 → return to origin (checkout continues automatically | settings shows new method selected)
Edge: session expired during 3DS → restore state after login; network loss → retry without re-entering
```

Count the steps and look for ones to remove. Every field and every screen loses some users. Collect information when it is needed, not up front ("progressive profiling").

### States: the forgotten screens

Every view has more states than the "happy path" mock-up shows. Design and implement all of them:

| State | Design question |
|---|---|
| **Empty (first use)** | What does a new user see with no data? Explain value and offer the first action ("Create your first project", sample data) |
| **Empty (no results)** | Why are there no results, and how to recover (clear filters, check spelling, suggestions) |
| **Loading** | Skeleton matching the layout; for long tasks, progress and the ability to leave |
| **Partial / streaming** | Show what is ready (Book 02's Suspense, AI streaming responses) |
| **Error** | What happened, why, what to do next, without losing input (Chapter 4) |
| **Offline / degraded** | What still works; queued actions; sync status (Book 03) |
| **Permission denied** | Why, and who can grant access |
| **Too much data** | Pagination, virtualization, truncation with "show more", search and filters |
| **Ideal** | The mock-up |

Many production bugs and support tickets come from states that were never designed, such as a blank page instead of an empty state, or an infinite spinner on error.

### Feedback and microinteractions

Every action needs immediate and proportionate feedback (Chapter 1): pressed states on buttons, inline confirmation ("Saved" next to the field), progress for multi-second operations, and toasts for background completions, with undo where applicable. **Microinteractions** are small, single-purpose interactions such as toggles, likes, pull-to-refresh and copy-to-clipboard confirmations. Animation should explain change. For example, an item animates into the cart icon to show where it went. Animation should never delay users: keep durations at roughly 150–300 ms for UI transitions, and respect `prefers-reduced-motion`.

### Modes, modals and interruptions

- **Modal dialogs** block everything else. Use them for short, focused decisions that must be made now. Do not use them for content users need to reference while doing something else, or for long forms. Accessible modals trap focus, close on `Esc`, and return focus to the element that opened them (Book 01).
- **Non-modal alternatives** are inline expansion, side panels (drawers) and new pages with clear return paths.
- Avoid unexpected **modes**, where the same action behaves differently depending on hidden state. If modes are necessary, as with edit and view modes, make the current mode obvious.
- **Notifications and interruptions** cost attention. Batch them, let users control them, and never use them for marketing disguised as alerts.

### Designing for different contexts

- **Responsive design**: adapt layout to screen size and input method. Design mobile-first for content priority, not merely by shrinking the desktop layout.
- **Input methods**: touch (no hover, larger targets), mouse, keyboard (every action reachable, visible focus, shortcuts for frequent actions), voice and assistive technologies.
- **Network and device constraints**: many users in India and other emerging markets use mid-range Android phones on variable networks. Test on real low-end devices and throttled networks (Book 04).
- **Internationalization**: text expansion (German is ~30% longer than English), right-to-left languages (Arabic, Hebrew, Urdu) with mirrored layouts using CSS logical properties, local formats for dates, numbers and currency (`Intl` APIs), names that do not fit "first/last" patterns, and multiple scripts (Hindi in Devanagari, Tamil and others need fonts and adequate line height).

!!! summary "Chapter summary"
    - Combine qualitative and quantitative research and prefer observed behaviour; interview about specific past behaviour; usability-test early with five users per round and iterate; measure success, time, errors and SUS.
    - Synthesize research into personas grounded in goals, jobs to be done, journey maps and opportunity solution trees.
    - Information architecture organizes by user objects and tasks, not by internal structure; navigation answers where am I, what can I do, where can I go; validate with card sorting and tree testing; label in users' words, consistently.
    - Map user flows with edge paths and remove steps; design every state (empty, loading, partial, error, offline, permission, overflow), not only the ideal.
    - Give immediate feedback, use purposeful short animations respecting reduced motion, reserve modals for focused decisions, and design for devices, networks, input methods and languages.

!!! exercise "Exercises"
    1. Interview three users of a product you build about the last time they performed a key task; extract their vocabulary and three pain points.
    2. Run a five-person usability test of one flow with a clickable prototype, recording task success and issues; fix the top issue and retest.
    3. Run a tree test of your product's navigation for five key tasks and propose a restructured IA for tasks below 70% success.
    4. List every state of one complex screen in your product and implement the ones that are missing.
    5. Test a key flow on a low-end Android phone with a throttled 3G profile and in a right-to-left locale; list and fix the problems.
