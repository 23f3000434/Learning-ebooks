# Enterprise Integrations, Data and Deployment Environments

## Where we are

Chapter 2 scoped the work. Building inside a customer's environment is different from building your own product: their identity provider, their legacy systems, their data quality and their security reviews. This chapter covers identity (SSO, SCIM), integration patterns, cleaning messy data, deployment environments (cloud, private networks, on-premises) and passing security reviews, applying Books 05, 08 and 09.

Ideas this chapter uses:

- **SSO with SAML or OIDC**: users log in once through the company's identity provider (Book 05, Chapter 6).
- **Integration pattern**: a standard way to connect systems, such as API calls, webhooks, file drops or database replication.
- **Data quality**: completeness, consistency and correctness of data; real customer data is usually poor.

## The problem

In a startup project you control everything. At a customer, nothing is yours: data lives in a 15-year-old ERP, a data warehouse, SharePoint folders and spreadsheets; access requires tickets and approvals; the network blocks outbound traffic; security requires a review before any data moves; and the API documentation is a PDF from 2019. FDEs spend much of their time making systems they did not design work together reliably.

## First principle: assume nothing about the customer's systems — verify with real calls and real data, and design for failure

## Identity and access

| Mechanism | Where you meet it | What to know |
|---|---|---|
| **SSO with SAML 2.0 or OIDC** | Users logging into your app with their company identity (Okta, Microsoft Entra ID, Google Workspace) | Configure metadata/issuer, map groups to roles, test with a non-admin account |
| **SCIM** | Automatic user provisioning and deprovisioning | Users removed in the identity provider must lose access in your app |
| **OAuth 2.0** | Accessing SaaS APIs on behalf of users or the organization (Microsoft Graph, Salesforce, Google) | Scopes, admin consent, refresh tokens, token storage |
| **Service accounts / API keys** | System-to-system integration | Least privilege, rotation, storage in a secret manager |
| **Cloud IAM roles** | Deploying into the customer's AWS/Azure/GCP account | Cross-account roles, workload identity, no long-lived keys |

Request access early — it is often the longest step.

## Integration patterns

| Pattern | Use when | Watch out for |
|---|---|---|
| **REST/GraphQL APIs** | Modern systems with APIs | Rate limits, pagination, inconsistent error formats, version changes |
| **Webhooks / events** | You need near-real-time changes | Signature verification, retries, duplicates, ordering |
| **Database access (read replica, views)** | Legacy systems without APIs | Get a read-only user and approved views; never write to their database directly |
| **Change data capture (CDC)** | Streaming changes from databases (Debezium, cloud DMS) | Schema changes, operational load |
| **Files: CSV/Excel/XML over SFTP or object storage** | Batch exports from ERPs and older systems | Encodings, delimiters, date formats, partial files, late files |
| **Data warehouse** (Snowflake, BigQuery, Databricks, Redshift) | Analytics data is already centralized | Freshness, cost of queries, governance rules |
| **iPaaS / connectors** (MuleSoft, Workato, Zapier, Fivetran) | The customer standardizes on one | Fit within their tooling rather than adding another |
| **RPA / UI automation** | Truly no other option | Fragile; last resort |

### Build integrations defensively

```typescript
// a resilient client for a customer API
async function fetchClaims(since: string): Promise<Claim[]> {
  const results: Claim[] = [];
  let cursor: string | undefined;
  do {
    const page = await withRetry(() => customerApi.get("/claims", { params: { since, cursor, limit: 200 } }), {
      retries: 5, retryOn: [429, 500, 502, 503, 504], backoffMs: 1000,      // respect Retry-After when present
    });
    for (const raw of page.data.items) {
      const parsed = ClaimSchema.safeParse(raw);                              // validate everything you receive
      if (parsed.success) results.push(parsed.data);
      else await quarantine("claims", raw, parsed.error);                     // don't drop silently, don't crash
    }
    cursor = page.data.next_cursor;
  } while (cursor);
  return results;
}
```

- **Idempotent writes** with external IDs so retries do not create duplicates.
- **Checkpointing**: remember the last successful sync point; resume after failures.
- **Quarantine** bad records with the reason, and report them to data owners.
- **Reconciliation**: daily counts and checksums between source and destination.
- **Observability**: per-integration dashboards (records synced, failures, lag) and alerts.

## Messy data

Real enterprise data is always messier than the sample you were shown.

| Problem | Example | Approach |
|---|---|---|
| Inconsistent formats | Dates as `03/04/2025`, `2025-04-03`, `3-Apr-25` | Explicit parsing rules per source; reject ambiguous values |
| Duplicates | Same customer in CRM 3 times with different spellings | Matching rules (normalized email/phone), human review for uncertain matches |
| Missing values | 30% of records lack a policy number | Understand why; decide default, lookup or manual handling |
| Encodings | Mojibake (`Ã©`) in names | Detect and convert encodings at ingestion |
| Free text with structure inside | Notes containing amounts and codes | Rules or LLM extraction with validation |
| Silent schema changes | Column renamed in a monthly export | Schema validation that alerts instead of corrupting data |

Profile the data first (counts, null rates, distinct values, ranges, examples of outliers) and share findings with data owners — they often do not know.

```sql
SELECT count(*) AS rows,
       count(*) FILTER (WHERE policy_no IS NULL) AS missing_policy,
       count(DISTINCT customer_id) AS customers,
       min(claim_date), max(claim_date)
FROM staging.claims_import;
```

!!! challenge "Checkpoint: profile messy data"
    Take a realistic messy CSV (or generate one with missing values, duplicate customers with different spellings, mixed date formats and currency symbols). Write a profiling script that reports nulls, duplicates and format variations per column, then a cleaning step. You are ready to continue if your report quantifies each problem and your cleaning is reproducible from raw input.

## Deployment environments

Where your software runs is often dictated by the customer's security posture:

| Model | Description | Implications |
|---|---|---|
| **Multi-tenant SaaS** | Customer uses your hosted product | Fastest; requires security review and data processing agreement |
| **Single-tenant / dedicated** | Isolated instance per customer in your cloud | More isolation; more operations work |
| **Customer cloud (BYOC / VPC deployment)** | Your software runs in the customer's AWS/Azure/GCP account | Infrastructure as code they can review; limited access for you; their network rules |
| **On-premises / air-gapped** | Customer data centers, sometimes no internet | Offline installers, local models or approved endpoints, long update cycles |

Skills that matter: Terraform or Bicep modules the customer can review; containers and Kubernetes (or their preferred platform); private networking (VPC peering, PrivateLink/Private Endpoints, VPNs); proxies and egress allow-lists; and clear documentation of every network flow.

## Security reviews

Enterprise customers will ask you to complete security questionnaires and attend review meetings. Prepare a reusable package:

- **Architecture and data-flow diagram**: what data goes where, encrypted how, stored how long.
- **Certifications and reports**: SOC 2 Type II, ISO 27001, penetration test summaries (your company provides these).
- **Data handling**: classification, retention and deletion, sub-processors (including AI model providers), data residency, whether data is used for training.
- **Access controls**: SSO, RBAC, audit logs, least privilege for your own staff.
- **AI-specific**: model providers used, data retention by providers, prompt-injection mitigations, human oversight, evaluation results.

Answer precisely and honestly; never guess on security questions — "I will confirm with our security team" is the right answer when unsure.

## What comes next

With access, integrations and data in place, the most common FDE deliverable today is an AI system that changes a workflow. Chapter 4 covers delivering AI systems for customers.

!!! summary "Chapter summary"
    - Request access early; understand SSO (SAML/OIDC), SCIM, OAuth, service accounts and cloud IAM.
    - Choose integration patterns that fit the customer's systems; build defensively with retries, validation, quarantine, idempotency, checkpoints and reconciliation.
    - Profile messy data early and share findings; validate schemas to catch silent changes.
    - Know the deployment models from SaaS to air-gapped and the networking they require.
    - Prepare a reusable, honest security-review package, including AI-specific answers.

!!! exercise "Exercises"
    1. Build a sync job that pulls paginated records from a public API, validates them with a schema, quarantines bad records, checkpoints progress, and survives being killed mid-run.
    2. Take a messy public dataset (government open data is ideal), profile it with SQL, and write a one-page data-quality report.
    3. Draw a data-flow diagram for one of your projects suitable for a customer security review.

!!! quiz "Quiz"
    1. A customer's ERP has no API, only nightly CSV exports. Design a reliable integration.
    2. Why do enterprise customers require SCIM in addition to SSO?
    3. Customer data has the same supplier under 14 different spellings. How do you handle it and keep it maintained?
    4. The customer requires everything to run inside their VPC with no internet egress. What changes for an LLM-based solution?
    5. What do security reviewers typically ask about, and how do you prepare?
