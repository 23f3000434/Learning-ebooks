# Forward Deployed Engineering Scenarios

## Where we are

Chapter 1 covered technical AI questions. This chapter covers forward deployed engineering scenarios: open-ended customer situations where the interviewer judges discovery questions, problem framing, scoping, technical approach and communication. The source is Book 14.

Ideas this chapter uses:

- **Discovery**: understanding the workflow, people and costs before proposing technology (Book 14, Chapter 2).
- **Scoping**: choosing a first deliverable with measurable value and controlled risk (Book 14, Chapter 2).

FDE interviews test whether you can turn ambiguity into a plan, build practical solutions quickly, and communicate with customers (Book 14). Use the structure: **clarify → frame → options → plan → risks → measurement**. Ask questions before proposing solutions; think out loud.

### S1. "A hospital wants to reduce the time doctors spend writing discharge summaries."

**Clarify**: Who writes them now (doctors, residents)? How long does each take? Where does the source information live (EHR notes, labs, medication lists)? What regulations apply (patient data must stay in-region; audit requirements)? What does a good summary look like — is there a template?

**Frame**: Generate a draft summary from structured EHR data and clinical notes for the doctor to review and sign, not an automatic summary.

**Plan**: Collect 50–100 historical cases with final summaries (de-identified for development, with approvals); build an eval with clinicians (factual accuracy, completeness of required sections, no invented information); prototype extraction plus drafting with citations back to source notes; integrate into the EHR workflow (side panel or draft field) rather than a separate app; deploy within the hospital's approved cloud region or through their cloud provider's model access.

**Risks**: hallucinated medications or doses (mitigate with citations, highlighting numbers that must be verified, mandatory review); data protection; clinician trust and adoption.

**Measure**: minutes per summary before and after, edit rate, error rate found in review, clinician satisfaction.

### S2. "Our AI assistant gives wrong answers about the customer's products 20% of the time. What do you do in your first week?"

1. Get 50–100 real failing and passing examples; confirm how "wrong" was measured.
2. Categorize failures: retrieval missed the right document? Document outdated or contradictory? Model ignored the source? Question ambiguous? Out of scope?
3. Build an eval set from these with expected answers and sources; measure the baseline.
4. Fix the largest category first: often retrieval (hybrid search, chunking, metadata filters for product versions) or content (outdated documents), then prompt rules (answer only from sources, say when unsure).
5. Re-measure; report to the customer with numbers and a plan; set up ongoing monitoring with user feedback.

### S3. "A retailer has inventory data in three systems that disagree."

Clarify which system is authoritative for what (warehouse management for physical stock, ERP for financials, e-commerce for reservations), how and when each updates, and what decisions depend on the data. Profile the disagreements (which SKUs, how big, timing patterns). Likely causes: sync delays, missed events, unit-of-measure differences, manual adjustments. Propose: define a source of truth per field; event-driven or CDC-based sync with idempotency and reconciliation jobs; dashboards of mismatches; alerting and a workflow for humans to resolve exceptions. Measure mismatch rate and stockouts or overselling incidents.

### S4. "A government agency wants to search 20 years of scanned documents but cannot send data outside its data center."

Clarify volume, languages, document types, scan quality, users, security classification and hardware available. Plan an on-premises pipeline: OCR (open-source or licensed engines that run locally), text cleanup, chunking with metadata (dates, departments, classification), keyword search plus semantic search with locally hosted embedding models and, if needed, a locally hosted open-weight LLM for question answering with citations. Permission filtering by classification. Start with a pilot collection and a relevance evaluation by agency staff. Risks: OCR quality on old scans, hardware limits for local models, access control. Discuss trade-offs: local model quality versus approved private cloud options if policy allows them later.

### S5. "The customer's security team is blocking the deployment."

Find out exactly what concerns they have; meet them early and treat them as partners. Provide a data-flow diagram, data classification and retention details, encryption, access controls and audit logging, certifications (SOC 2, ISO 27001), sub-processors (including model providers and their data retention and training policies), and options such as deployment in their cloud account, private networking or regional processing. Offer a phased approach (pilot on non-sensitive data). Never promise what you cannot verify; bring your company's security team in for questions you cannot answer.

### S6. "The executive sponsor wants a full rollout in four weeks; your estimate is ten."

Explain the estimate with its main drivers and risks; offer options: a narrower scope (one team, one document type) in four weeks, more resources on parallelizable parts, or the full rollout in ten. Make trade-offs explicit and let the sponsor choose; document the decision. Show progress weekly to keep trust.

### S7. "A pilot is technically successful but users are not adopting it."

Go and watch users. Common causes: it lives outside their main tool; it adds steps; outputs need too much editing; users do not trust it; incentives or metrics discourage it; training was missing. Fix the workflow fit (embed in their tool, shorter outputs, keyboard shortcuts), involve champions, train with their own cases, show measured benefits, and gather feedback weekly.

### S8. Live coding: "Here is a CSV export from a customer's ERP and an API for our product. Import the data."

What interviewers watch: you inspect the data first (encodings, delimiters, dates, duplicates, missing values); you validate rows with a schema and collect errors instead of crashing; you make the import idempotent (upsert by external ID); you handle API pagination, rate limits and retries; you log progress and produce a summary report (imported, skipped with reasons); you write a couple of tests; and you explain what you would add for production (checkpointing, monitoring, scheduling).

### S9. Take-home: "Build a small AI-powered tool for a support team."

Keep scope tight and polish: a clear README with setup in one command, architecture and decisions; a simple UI; structured outputs validated with a schema; an eval set of 20–30 examples with results; handling of errors, rate limits and refusals; no secrets in the repository; notes on how you would productionize (auth, logging, cost controls, privacy). Interviewers value judgment and clarity more than feature count.

### S10. Questions FDE interviewers often ask about your experience

- Tell me about a time you worked with a difficult stakeholder or customer.
- Describe a time requirements were unclear. What did you do?
- Tell me about something you built quickly that people actually used.
- When did you push back on a request, and how?
- Describe a time you debugged a problem in a system you did not know.

Prepare STAR stories for these (Chapter 4).

!!! challenge "Checkpoint: run a mock scenario"
    With a friend playing the customer (or by writing both sides), run one scenario from this chapter for 30 minutes. You are ready to continue if you asked at least five discovery questions before proposing anything, stated a measurable success criterion, and proposed a first milestone of two weeks or less.


## What comes next

Chapter 3 covers the coding round: how to approach problems, the core patterns and worked problems.

!!! quiz "Quiz"
    1. In a scenario, the customer insists on a fine-tuned model. How do you respond?
    2. What are the first five questions you would ask a hospital that wants "AI for discharge summaries"?
    3. The customer's data is far worse than expected in week 2. What do you do?
    4. How do you show business value to an executive after a 6-week pilot?
    5. What is the most common mistake candidates make in FDE scenarios?
