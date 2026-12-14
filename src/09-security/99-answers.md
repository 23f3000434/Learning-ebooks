# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## The Security Mindset and Threat Modeling

**Checkpoint.** Reset tokens must be random, single-use, short-lived and stored hashed; the response must not reveal whether the email exists.

1. Ransomware: availability (and possibly integrity). Leaked addresses: confidentiality. Changed prices: integrity.
2. Parameterised queries (primary), plus input validation with allow-lists, a database user with least privilege (no DDL rights), and monitoring for errors that indicate attack attempts.
3. Score each threat by likelihood (exposure, attacker effort) and impact (data, money, safety), then fix high-high first and accept or monitor low-low ones, with written reasons.
4. Attackers find hidden URLs through scanning, leaks, JavaScript bundles and logs. The page still needs authentication and authorization; obscurity only adds a small delay.
5. Collect only data needed for a stated purpose (data minimisation), honour deletion/erasure requests, obtain consent where required and report breaches within the required time.

## Cryptography Every Engineer Must Understand

**Checkpoint.** GCM authenticates the ciphertext; any change makes decryption fail instead of returning garbage.

1. Neither. Base64 is an encoding (reversible formatting for binary data); SHA-256 is a one-way hash (integrity and fingerprints). Encryption needs a key to reverse.
2. SHA-256 is fast, so attackers try billions of guesses per second on GPUs; Argon2id and bcrypt are deliberately slow and (Argon2) memory-hard, making each guess expensive.
3. Reusing a nonce with the same key reveals the XOR of plaintexts and allows forging authentication tags; confidentiality and integrity both fail.
4. `===` returns as soon as a byte differs, so the response time leaks how many leading bytes matched, letting an attacker guess a valid MAC byte by byte.
5. Forge tokens with any claims and no signature. Configure verification with an explicit allow-list of algorithms (for example only `RS256` or `EdDSA`) and a known key.

## The OWASP Top 10: Attacks and Defenses

**Checkpoint.** Ownership checks in queries and allow-listed fields are the two defences against most access-control bugs.

1. Request `http://169.254.169.254/latest/meta-data/iam/...` to read cloud credentials. Defences: allow-list destinations (or deny private/link-local ranges after DNS resolution), require IMDSv2, and route fetches through a restricted proxy without access to internal networks.
2. Authentication failures (account enumeration). Use a generic message: "Invalid email or password", with the same response time either way.
3. Mishandling of exceptional conditions. Fail closed: if a security or payment check errors, deny the operation and log it.
4. Software supply chain failures. Dependency scanning in CI (Dependabot/Renovate, SCA tools) with SLAs for patching critical issues and an inventory (SBOM) of what runs in production.
5. Security logging and alerting failures. Alerts on unusual rates of failed logins per account and per IP, combined with rate limiting and MFA.

## Browser Security: Same-Origin Policy, XSS, CSRF, CSP and CORS

**Checkpoint.** Report-only mode lets you find violations without breaking the site first.

1. Stored XSS: a comment containing script runs in every viewer's browser. Render as text (default React escaping), or sanitise with a trusted library (DOMPurify) when limited HTML is required; add CSP as a second layer.
2. CORS is a browser rule: it controls whether a page from another origin may read responses. Non-browser clients ignore it. It protects users' browsers (and their cookies) from malicious sites reading your API responses.
3. A malicious site auto-submits a hidden form to `POST /transfer`; the browser attaches the cookie. Defences: `SameSite=Lax`/`Strict` cookies, and CSRF tokens (or checking `Origin`/`Sec-Fetch-Site` headers).
4. Without inline scripts allowed and with scripts restricted to nonces or trusted origins, injected markup cannot execute script even if it reaches the page.
5. Clickjacking: another site loading your page in an invisible frame and tricking users into clicking buttons.

## API and Backend Security

**Checkpoint.** Allow-listing output is the mirror of allow-listing input.

1. Exposure of hashes (offline cracking) and internal flags (helping attackers). Return a DTO with only the needed fields.
2. Resource exhaustion (denial of service through expensive queries). Limit query depth and complexity (cost analysis), paginate lists, set timeouts, and rate-limit per client.
3. Even if a query forgets the `tenant_id` filter, the database enforces policies that return only the current tenant's rows (with the tenant set per session/transaction).
4. Path traversal (`../../etc/passwd`) and overwriting other files; stored XSS via HTML/SVG files served from your domain. Generate random storage keys, validate type by content, store outside the web root or in object storage, and serve with safe headers from a separate domain.
5. A database leak would not reveal usable keys (like passwords). Showing the key once means it is never stored in plaintext; users can only rotate it.

## Secrets, Supply Chain, Container and Cloud Security

**Checkpoint.** Findings in history still matter: anything ever pushed must be treated as exposed.

1. Revoke and rotate the secret immediately; check logs for use of it during the exposure; then remove it from history if needed and add scanning to prevent recurrence.
2. Tags can be moved to malicious code by whoever controls (or compromises) that repository. Pin actions to a full commit SHA and review updates.
3. Effectively control the host: access devices, load kernel modules, escape to the node, and reach other containers' data.
4. S3 Block Public Access at the account level, and organisation policies (SCPs) or Config rules that prevent or detect public buckets.
5. Never trust a request because of where it comes from on the network; verify identity and authorisation on every request. The admin tool requires SSO with MFA and per-request authorisation instead of "only reachable on the VPN".

## Security for AI Applications, and a Secure Development Lifecycle

**Checkpoint.** Defences should not rely on the model refusing; limit what any output can do.

1. The model cannot reliably tell instructions from data, so the email can steer it into exfiltrating data. Defences: require human confirmation for sending to new recipients, restrict tools (allow-listed recipients, read-only by default), and separate untrusted content from privileged actions.
2. Prompt injection or simple extraction can reveal anything in the context; models do not enforce secrecy. Keep secrets in code and tools, scoped per user.
3. Employees could retrieve documents they are not allowed to see. Store access metadata with each chunk and filter retrieval by the requesting user's permissions.
4. Requirements: security requirements and abuse cases. Design: threat modelling. Implementation: secure coding standards, code review, SAST and dependency scanning. Verification: security tests, DAST, pentests. Release: hardening checks and sign-off. Response: incident response plan, vulnerability disclosure and postmortems.
5. XSS. Treat model output as untrusted: render as text or sanitise, and use CSP.
