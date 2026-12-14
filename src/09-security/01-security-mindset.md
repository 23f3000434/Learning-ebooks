# The Security Mindset and Threat Modeling

## Where we are

Books 05 and 08 built and deployed backends, and several chapters already applied security rules: never trust the client, hash passwords, use parameterised queries, keep secrets on the server, least privilege in IAM. This book explains the reasoning behind those rules and covers the attacks systematically. It starts with how attackers think and how to find threats in a design before writing code.

How this book is built:

- Chapter 1: the security mindset, principles and threat modelling.
- Chapter 2: the cryptography engineers must use correctly.
- Chapters 3–5: attacks and defences (OWASP Top 10, browser security, API security).
- Chapter 6: secrets, supply chain, containers and cloud.
- Chapter 7: AI application security and a secure development lifecycle.

Ideas this chapter uses:

- **Trust boundary**: the line where data passes from something you do not control (a browser, a third party) to something you do; checks belong at these lines (Book 00, Chapter 8).
- **Authentication vs authorization**: who you are versus what you may do (Book 05, Chapter 6).
- **Attack surface**: every way input can enter a system: endpoints, files, headers, queues, dependencies, people.

## The problem

Developers think about how a system should work. Attackers think about how it can be **made** to work differently: sending inputs nobody expected, calling endpoints in the wrong order, replaying requests, abusing features at scale. Most breaches do not involve genius hackers — they exploit ordinary mistakes: a missing authorization check, a leaked key, an unpatched library, a misconfigured storage bucket.

## First principle: security is about protecting assets from threats by controlling trust

- **Assets**: what is valuable — user data, money, credentials, availability, reputation, compute (attackers mine crypto or send spam with your servers).
- **Threats**: who might attack and how — automated bots, fraudsters, competitors, malicious insiders, compromised dependencies.
- **Trust boundaries**: places where data or control crosses from less trusted to more trusted (browser → API, internet → VPC, user content → HTML, third-party package → your process). **Every trust boundary needs a check.**

## The CIA triad

| Property | Meaning | Violated by |
|---|---|---|
| **Confidentiality** | Only authorized parties can read data | Data leaks, IDOR, stolen backups |
| **Integrity** | Data and systems are not altered without authorization | Tampered prices, SQL injection, forged requests |
| **Availability** | Systems work when needed | DDoS, resource exhaustion, ransomware |

Plus **authenticity** (who did it) and **non-repudiation** (they cannot deny it) — achieved with authentication, signatures and audit logs.

## Core principles

1. **Never trust input.** Everything from outside a trust boundary is attacker-controlled: request bodies, headers, cookies, query strings, file uploads, webhooks, data from other services, even your own database if others can write to it — and AI model outputs.
2. **Least privilege.** Every user, service, process and key gets only the permissions it needs, for as short a time as possible.
3. **Defense in depth.** Multiple independent layers, so one failure is not fatal (input validation + parameterized queries + DB permissions + network isolation + monitoring).
4. **Secure by default / fail closed.** New endpoints require auth unless explicitly public; errors deny access rather than allow it.
5. **Minimize attack surface.** Fewer exposed ports, endpoints, dependencies, features, admin panels and stored data.
6. **Keep it simple.** Complex security logic hides bugs. Use well-tested libraries and platform features; never invent your own cryptography.
7. **Assume breach.** Design so a compromise of one part is detected quickly and its damage is contained (segmentation, short-lived credentials, encryption, logging).
8. **Security is a process.** Patch, review, monitor and improve continuously.
9. **Complete mediation.** Check authorization on every access to every resource, not once at login or only in the UI; do not cache permission decisions longer than you can afford to be wrong.
10. **Separation of duties.** No single person or key can complete a high-risk action alone: deploys need review, refunds above a limit need a second approver, admins cannot approve their own access.
11. **No security through obscurity.** Assume attackers know your design, endpoints and source code; secrets (keys, passwords) are the only things that must stay secret. Hidden URLs and unusual ports are not access control.
12. **Fix root causes correctly.** When you find a vulnerability, find out why it happened, fix every instance of the pattern (search the codebase), add a test that would have caught it, and improve the shared library or default so it cannot recur.

These match the **OWASP secure design principles**. Chapter 3 turns them into the OWASP Top 10 risks and OWASP's Proactive Controls.

!!! challenge "Checkpoint: threat-model a feature"
    Draw a data-flow diagram of a "password reset by email" feature (browser, API, database, email provider) with trust boundaries, and list at least one STRIDE threat per element with a mitigation. You are ready to continue if your list includes token guessing, token reuse, account enumeration and email interception risks.

## Threat modeling

**Threat modeling** is structured thinking about what can go wrong, done during design (cheap) rather than after a breach (expensive). Four questions (Adam Shostack):

1. **What are we building?** Draw a data-flow diagram: actors, processes, data stores, data flows, trust boundaries.
2. **What can go wrong?** Use a framework such as STRIDE.
3. **What are we going to do about it?** Mitigate, accept, transfer, or avoid each risk.
4. **Did we do a good job?** Review, test, and update as the system changes.

### STRIDE

| Threat | Violates | Example | Typical mitigation |
|---|---|---|---|
| **S**poofing | Authenticity | Attacker logs in as another user with stolen credentials | Strong auth, MFA/passkeys, session security |
| **T**ampering | Integrity | Changing the price in a checkout request | Server-side calculation, signatures, validation |
| **R**epudiation | Non-repudiation | "I never approved that refund" | Audit logs, signed actions |
| **I**nformation disclosure | Confidentiality | API returns other users' data; verbose error messages | Authorization checks, minimal responses, encryption |
| **D**enial of service | Availability | Huge uploads, expensive queries, login floods | Rate limits, size limits, timeouts, CDN/WAF |
| **E**levation of privilege | Authorization | Normal user calls admin endpoint; mass assignment of `role` | Deny-by-default authorization, schemas |

### Example: threat modeling a checkout flow

```text
[Browser] ──HTTPS──► [API: POST /checkout] ──► [Orders DB]
                            │                   [Payment provider] ◄── webhook ── [Provider]
   trust boundary: internet → API;  API → provider;  provider → webhook endpoint
```

| Threat | Mitigation |
|---|---|
| Client sends manipulated prices/discounts | Server recomputes totals from DB prices and validates coupons |
| Replay of checkout request causes double charge | Idempotency keys |
| Forged payment-success webhook | Verify provider signature and timestamp; confirm via provider API |
| User checks out another user's cart | Cart scoped to session user |
| Card data exposure | Provider-hosted fields; never touch raw card data |
| Coupon brute forcing | Rate limiting, unguessable codes, per-user limits |
| Bot inventory hoarding | Rate limits, bot detection, reservation expiry |

## Risk prioritization

Not everything can be fixed at once. Rate risks by **likelihood × impact**, and fix high ones first. Public frameworks help: **CVSS** scores vulnerabilities; **OWASP Risk Rating**; for organization-wide programs, **NIST Cybersecurity Framework** and **ISO 27001**; for customers, **SOC 2** reports (common requirement in B2B sales).

## Security and privacy laws (awareness)

Know which apply to you: **GDPR** (EU personal data), **India's DPDP Act 2023** (digital personal data: consent, purpose limitation, breach notification), **CCPA/CPRA** (California), **HIPAA** (US health data), **PCI DSS** (card payments). Common requirements: collect only needed data, get consent where required, protect it, allow access and deletion, notify breaches within deadlines, and record processing activities. Involve legal/privacy experts for specifics.

## What comes next

Many defences depend on cryptography: hashing passwords, encrypting data, signing tokens and TLS. Using it wrongly is one of the most common serious mistakes. Chapter 2 explains the primitives and how to use them safely.

!!! summary "Chapter summary"
    - Security protects assets from threats by placing checks at every trust boundary.
    - CIA triad plus authenticity and non-repudiation.
    - Principles: never trust input, least privilege, defense in depth, fail closed, small attack surface, simplicity, assume breach.
    - Threat model during design with data-flow diagrams and STRIDE; prioritize by likelihood × impact.
    - Know the privacy and security regulations that apply to your product.

!!! exercise "Exercises"
    1. Draw a data-flow diagram of your Book 05 API with trust boundaries and list two STRIDE threats per boundary.
    2. Threat-model a "forgot password" flow. List at least six threats and their mitigations.

!!! quiz "Quiz"
    1. Map each to the CIA triad: ransomware encrypts your database; an API leaks other users' addresses; an attacker changes prices in transit.
    2. Give an example of "defence in depth" for preventing SQL injection.
    3. A team ranks threats by "how scary they sound". Describe a better prioritisation using likelihood and impact.
    4. Why is "security through obscurity" (for example hiding an admin page at an unusual URL) not a defence on its own?
    5. Name two obligations under India's DPDP Act (or GDPR) that affect how you design a user database.
