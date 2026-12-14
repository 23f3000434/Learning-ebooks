# Measuring UX: Product Analytics, Experiments and Inclusive Design at Scale

## The problem

A redesigned onboarding flow ships. The team believes it is better. A week later, sign-ups are up 4%, but nobody knows whether:

- the redesign caused it, or a marketing campaign did;
- the new users activate and stay, or just sign up;
- the change hurt any group, such as screen-reader users or people on slow phones.

Without measurement, design debates become opinion contests won by the most senior person. Measuring UX well requires event instrumentation, the right metrics, controlled experiments with correct statistics, and checks that the product works for everyone.

## First principle: define what success means for users and the business before shipping, instrument behaviour to observe it, attribute changes with controlled experiments, and segment results so averages do not hide the people a change harms

## Instrumentation

Product analytics starts with **events**: records of user actions with properties.

```typescript
analytics.track("checkout_completed", {
  order_id: "o_81234",
  value_minor: 249900,
  currency: "INR",
  items: 3,
  payment_method: "upi",
  checkout_version: "v2",            // which design variant
  platform: "android_web",
});
```

Principles:

- Keep a **tracking plan**: a versioned document, or schema in code, listing each event, its properties, their types and its owner. Use consistent naming (`object_action` in the past tense: `order_placed`, `filter_applied`). Undefined ad-hoc events quickly become unusable.
- **Validate events** against the plan, both in CI and at ingestion. Segment Protocols, RudderStack tracking plans and Avo do this. Broken analytics are worse than none, because they mislead.
- **Track server-side** where possible for business events such as orders and payments. Client-side tracking loses events to ad blockers, closed tabs and flaky networks, often 10–30%.
- **Respect privacy and consent**: collect only what you need, avoid personal data in event properties, honour consent choices, and comply with DPDP and GDPR (Book 28, Chapter 6).
- Tools: Amplitude, Mixpanel, PostHog (open source, with feature flags, experiments and session replay), Heap, Google Analytics 4. Or a warehouse-native approach: events in your warehouse, analysed with SQL and dbt.

## Metrics that matter

### Behavioural metrics

| Metric | Question |
|---|---|
| **Conversion rate** through a **funnel** | Of users who start a flow, what fraction completes each step? Where do they drop? |
| **Activation** | Did new users reach the "aha" moment (e.g. created first project and invited a teammate within 7 days)? |
| **Retention** (cohort curves) | Of users who started in week W, what fraction is active in weeks W+1, W+2, ...? Does the curve flatten (product-market fit) or decay to zero? |
| **Engagement / frequency** | DAU/MAU ratio, sessions per user, key actions per week |
| **Task success and time on task** | Can users complete core tasks, and how long does it take? (from usability tests or instrumented flows) |
| **Feature adoption** | Share of active users who use a feature at least once and repeatedly |
| **Errors and rage signals** | Validation errors per form submit, rage clicks, repeated attempts, support contacts per 1,000 users |

### Attitudinal metrics

- **SUS** for usability (Chapter 2).
- **CSAT**: "How satisfied were you with ...?" asked right after an interaction.
- **NPS** (Net Promoter Score). It is widely used, and its validity as a predictor is debated. Treat it as one signal, and read the free-text answers.
- **Customer Effort Score**: "How easy was it to ...?" after support or key tasks.

### Frameworks for choosing metrics

- Google's **HEART** framework covers Happiness, Engagement, Adoption, Retention and Task success. For each dimension, define **goals → signals → metrics** for the feature in question.
- A **north star metric** captures the core value delivered, for example "weekly orders delivered on time", supported by input metrics that teams can influence.
- Always pair a target metric with **guardrail metrics** that must not get worse: latency, error rates, refunds, unsubscribes, accessibility complaints, and revenue per user.

### Funnel analysis in SQL

```sql
-- step conversion for checkout over the last 7 days (events table in the warehouse)
WITH steps AS (
  SELECT user_id,
         MIN(CASE WHEN event = 'cart_viewed'        THEN ts END) AS t_cart,
         MIN(CASE WHEN event = 'address_entered'    THEN ts END) AS t_address,
         MIN(CASE WHEN event = 'payment_started'    THEN ts END) AS t_payment,
         MIN(CASE WHEN event = 'checkout_completed' THEN ts END) AS t_done
  FROM events
  WHERE ts >= current_date - INTERVAL '7 days'
  GROUP BY user_id
)
SELECT COUNT(t_cart)                                                     AS cart,
       COUNT(CASE WHEN t_address > t_cart    THEN 1 END)                   AS address,
       COUNT(CASE WHEN t_payment > t_address THEN 1 END)                   AS payment,
       COUNT(CASE WHEN t_done    > t_payment THEN 1 END)                   AS completed
FROM steps;
```

Funnels show **where** users drop, and qualitative methods show **why**: session replays (with privacy masking), usability tests and surveys at the drop-off point.

## A/B testing

An **A/B test** (online controlled experiment) randomly assigns users to a control and one or more variants, and compares metrics. Randomization makes the groups statistically equivalent, so differences are caused by the change, not by seasonality, campaigns or user mix.

### Designing the experiment

1. **Hypothesis**: "Showing UPI as the default payment method will increase checkout completion for Android web users, because most of them pay with UPI."
2. **Primary metric** (completion rate), **guardrails** (payment failure rate, refunds, latency), and the **randomization unit**. Usually this is the user, not the session or page view, so that each person has a consistent experience.
3. **Minimum detectable effect (MDE)** and **sample size**, decided before starting.

The sample size per group needed to detect a change in a conversion rate, with a two-sided significance level of 5% and 80% power, was computed for this book with the standard two-proportion formula:

| Baseline rate | Target rate (effect) | Users needed per group |
|---|---|---|
| 5% | 5.5% (+10% relative) | 31,234 |
| 5% | 6% (+20% relative) | 8,158 |
| 20% | 22% (+10% relative) | 6,510 |

Small effects on low baseline rates need large samples. Products with little traffic cannot detect small changes, and should test bold changes or rely on qualitative research.

### Analysing results

Suppose 30,000 users per group, with 1,500 conversions in control (5.0%) and 1,650 in the variant (5.5%). A two-proportion z-test gives z = 2.75 and p ≈ 0.006. The 95% confidence interval for the difference is +0.14 to +0.86 percentage points. The improvement is statistically significant, and its plausible size ranges from small to substantial. Report the **interval**, not only the p-value.

The most common mistakes, each of which produces false wins:

| Mistake | Why it is wrong | Remedy |
|---|---|---|
| **Peeking**: checking daily and stopping at the first p < 0.05 | Inflates false positives far above 5% | Fixed sample size decided in advance, or sequential testing methods designed for continuous monitoring (used by Optimizely, Statsig, Eppo) |
| Many metrics and segments, reporting whichever is significant | Multiple comparisons: 1 in 20 is significant by chance | One primary metric; correct for multiple tests; treat segment findings as hypotheses |
| **Sample ratio mismatch** (50/50 split shows 50,000 vs 48,200) | Assignment or logging bug biases results | Chi-square check of group sizes; investigate before trusting results |
| Too short (2 days) | Day-of-week effects, novelty effect | Run full weeks (at least 1–2) |
| Randomizing by page view | Same user sees both variants | Randomize by user ID (or account for B2B) |
| Ignoring network effects | Marketplace or social changes affect control users too | Cluster or switchback experiments |

Variance-reduction techniques such as **CUPED**, which uses each user's pre-experiment behaviour as a covariate, reach significance with fewer users. Experimentation platforms (Statsig, Eppo, GrowthBook, Optimizely, PostHog) implement assignment, analysis and these safeguards. *Trustworthy Online Controlled Experiments* (Kohavi, Tang and Xu) is the standard reference.

### What experiments cannot tell you

Experiments measure short-term behaviour on chosen metrics. They cannot tell you:

- why users behaved that way;
- long-term effects (a dark pattern can win a 2-week test and lose customers over a year);
- anything about changes that are too small to detect.

Combine experiments with qualitative research and long-term holdouts, where a small group never receives the changes so that cumulative effects can be measured.

## Inclusive design at scale

Averages hide harm. A change that improves conversion overall can make the product unusable for some users. Measure and test for inclusion explicitly.

### Accessibility as a continuous practice

Book 01 covers accessibility techniques. At product scale:

- **Automated checks in CI** (axe-core in unit and end-to-end tests, Lighthouse CI) catch roughly a third of WCAG issues, such as contrast, missing labels and ARIA misuse.
- **Manual testing** catches the rest: keyboard-only walkthroughs of key flows, screen-reader testing (NVDA with Firefox or Chrome, JAWS, VoiceOver on macOS and iOS, TalkBack on Android), zoom to 200–400%, and reduced motion.
- **Testing with disabled users**: paid sessions with people who use assistive technology daily find problems that no checklist does.
- Track accessibility issues as bugs with severity and SLAs. Include accessibility acceptance criteria in definitions of done.
- **Legal context**: the European Accessibility Act applies to many digital products and services in the EU from June 2025. India's Rights of Persons with Disabilities Act 2016 and accessibility standards apply to government and many public-facing services. The US ADA is litigated frequently for websites. WCAG 2.1/2.2 AA is the common technical benchmark.

### Segment your metrics

Break key metrics down by:

- device class (low-end Android vs high-end), network quality and geography;
- language and locale;
- new vs returning users;
- assistive-technology use, where users consent to share it or it can be inferred carefully (for example via accessibility settings in native apps);
- age groups, where relevant and collected ethically.

A checkout redesign that adds 400 KB of JavaScript may raise conversion on fast iPhones and lower it on ₹10,000 Android phones. Only segmenting shows this, and that segment may be most of your market.

### Designing for diversity

- **Situational and temporary disabilities**: one-handed use while holding a child, bright sunlight, a broken arm, noisy environments (captions). Designing for permanent disabilities helps everyone in these situations. Microsoft's Inclusive Design toolkit calls this the "persona spectrum".
- **Literacy and digital familiarity**: plain language, icons with labels, voice input, and step-by-step flows. These matter for products reaching first-time internet users, a large audience in India.
- **Cognitive accessibility**: consistent navigation, no time limits (or adjustable ones), clear error recovery, minimal distractions (WCAG 2.2 added criteria such as consistent help and redundant entry).

!!! summary "Chapter summary"
    - Instrument with a versioned tracking plan, validated events, server-side business events and privacy by design.
    - Use behavioural metrics (funnels, activation, cohort retention, engagement, task success, errors) and attitudinal ones (SUS, CSAT, NPS, CES), chosen with HEART or a north star plus guardrails.
    - A/B tests randomize users to attribute causation; fix the hypothesis, primary metric, guardrails, MDE and sample size in advance (5% → 5.5% needs ~31,000 users per group); report confidence intervals.
    - Avoid peeking, multiple-comparison fishing, sample ratio mismatch, short tests, page-view randomization and network-effect contamination; use CUPED and experimentation platforms; complement with qualitative research and holdouts.
    - Treat accessibility as continuous (automated + manual + disabled users, tracked as bugs, legally required in many markets) and segment metrics by device, network, language and ability so averages do not hide harm.

!!! summary "Book 29 summary"
    You can now design interfaces around how people perceive, remember, decide and act; run interviews and usability tests and structure information in users' terms; design complete flows and every screen state; apply typography, colour, contrast, spacing and hierarchy systematically; build forms with good inputs, validation and error messages and write clear UX copy; build and use design systems with tokens, accessible components and Figma; and measure UX with instrumented metrics, statistically sound experiments and segmented, inclusive evaluation. Next: **Book 30 — Mathematics for Computer Science**.

!!! exercise "Exercises"
    1. Write a tracking plan for one key flow of your product and validate events against it in CI.
    2. Build a funnel and weekly retention cohorts for your product (or a public dataset) in SQL and identify the largest drop-off.
    3. Compute the sample size for an experiment on your product's main conversion metric with a realistic MDE; decide whether an A/B test is feasible.
    4. Simulate an A/A test with peeking every day for 30 days and measure how often a "significant" difference appears.
    5. Segment a key metric by device class and network type; if a segment underperforms, run a usability test with users from it.
