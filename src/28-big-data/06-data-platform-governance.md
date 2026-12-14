# Running a Data Platform: Architecture, Governance, Privacy, Cost and ML Data

## The problem

A data platform starts as a few pipelines and grows into hundreds of tables, dozens of teams and a cloud bill that rivals production infrastructure. Then the questions arrive:

- Who can see customer phone numbers?
- Where did this number in the board deck come from?
- Can we delete a user everywhere within 30 days, as the law requires?
- Why did the warehouse bill double this month?
- Which features did the ML model train on?

A platform that cannot answer these is a liability, however good its pipelines are.

## First principle: a data platform must make data discoverable, trustworthy, secure and affordable by default — through catalogs and lineage, ownership, access control and privacy built into storage and pipelines, and cost attributed to the teams that cause it

## Reference architecture

```text
sources                  ingestion              storage & compute               consumption
─────────                ─────────              ─────────────────               ───────────
OLTP databases ──CDC──►  Kafka / connectors ─►  object storage + Iceberg/Delta  ─► BI (Looker, Superset, Power BI)
SaaS APIs ─────────────► (Fivetran/Airbyte) ─►  warehouse / lakehouse engines   ─► notebooks, data science
app events ─────────────► collectors ─────────►  Spark / Flink / dbt              ─► ML training & feature store
files ──────────────────►                        catalog + governance             ─► reverse ETL, APIs, data products
                          orchestration (Airflow/Dagster) · quality & observability · lineage · access control · cost
```

### Centralized platform or data mesh

- **Centralized data team**: one team builds and owns pipelines for everyone. This works at small scale, but becomes a bottleneck, and the central team lacks domain knowledge.
- **Data mesh** (Zhamak Dehghani) rests on four principles:
  1. Domain teams own their data as **data products**.
  2. Each product has an owner, a contract, SLAs and documentation.
  3. A **self-serve platform** provides the tooling.
  4. **Federated computational governance** sets global rules, such as security, interoperability and naming, enforced automatically.

  Mesh is an organizational model. It requires mature platform tooling and domain teams willing to own data quality. Many organizations adopt the data-product and ownership ideas without a full reorganization.

## Discovery, metadata and lineage

A **data catalog** answers "what data exists, what does it mean, who owns it, can I trust it?"

- Tools: DataHub, OpenMetadata, Atlan, Unity Catalog, Collibra.
- They hold descriptions, owners, tags, usage statistics and quality status.
- They link to the dbt documentation and data contracts (Chapter 5).

**Lineage** traces each dataset and column back to its sources through every transformation, so you can answer "if this source column changes, which dashboards break?" and "where did this number come from?". It is captured automatically from dbt manifests, SQL parsing, Spark listeners, and the **OpenLineage** standard (supported by Airflow, Spark, dbt and Flink, with Marquez as a reference backend). Column-level lineage is especially valuable for impact analysis and for tracing personal data.

## Access control and security

- **Least privilege by role**: analysts read marts, engineers read and write staging for their domain, and service accounts read only what each job needs. Grant to groups, never to individuals.
- **Fine-grained controls**:
  - column masking, for example showing `XXXXXX4321` for phone numbers unless the user holds a PII role;
  - row-level security, for example regional managers see only their region;
  - tag-based policies, where tagging a column `pii.email` automatically applies the masking policy everywhere it appears.

```sql
-- Snowflake: tag-based masking policy
CREATE MASKING POLICY pii_mask AS (val STRING) RETURNS STRING ->
  CASE WHEN IS_ROLE_IN_SESSION('PII_READER') THEN val ELSE regexp_replace(val, '.(?=.{4})', '*') END;
ALTER TAG governance.pii SET MASKING POLICY pii_mask;
ALTER TABLE crm.customers MODIFY COLUMN phone SET TAG governance.pii = 'phone';
```

- **Encryption** at rest (KMS-managed keys) and in transit; customer-managed keys where contracts require them.
- **Auditing**: query history and access logs reviewed for unusual access, for example someone exporting a whole customer table.
- **Notebooks and exports** are a common leak path. Restrict downloads of raw PII, and scan for credentials in notebooks.
- **Credential vending** through the catalog, as described in Chapter 3, so that no engine has blanket bucket access.

## Privacy engineering

Regulations such as the EU GDPR, India's Digital Personal Data Protection Act 2023 (DPDP) and its 2025 Rules, and California's CCPA/CPRA impose requirements. Each one needs engineering work:

| Requirement | Engineering |
|---|---|
| Data minimization and purpose limitation | Collect only needed fields; tag data with purposes; drop or aggregate what is not needed |
| Retention limits | Partition by date and automatically expire partitions (lifecycle rules, Iceberg snapshot expiry) |
| Right to erasure | Find a person's data everywhere (lineage + identifiers), delete with row-level deletes, expire snapshots and backups within the deadline |
| Consent | Store consent state; filter processing by it (marketing pipelines exclude non-consenting users) |
| Cross-border transfer and localization | Region-specific storage and processing; keep data in required jurisdictions |
| Breach notification | Know what data is where, to assess scope quickly |

Techniques:

- **Pseudonymization**: replace direct identifiers with tokens or keyed hashes (HMAC with a secret key, not plain SHA-256 of an email, which can be reversed by hashing candidate emails). Keep the mapping in a separate, tightly controlled service.
- **Crypto-shredding**: encrypt each user's PII with a per-user key and destroy the key to "delete" the data everywhere, including in immutable logs and backups.
- **Aggregation and k-anonymity thresholds** for published statistics, for example suppressing groups smaller than 10. **Differential privacy** adds calibrated noise for strong guarantees, as used by the US Census and in Apple and Google telemetry.
- **Synthetic or masked data** for development and testing. Never copy production PII to laptops or development environments.

## Cost management (FinOps for data)

Data platforms easily waste money. The largest costs are usually:

- warehouse compute left running or oversized;
- repeated full-table scans by dashboards;
- full refreshes of large models that could be incremental;
- Spark clusters with idle executors;
- duplicate copies of data;
- unlimited retention of raw data.

Practices:

- **Attribute cost**: tag clusters and warehouses by team or project, and label BigQuery jobs. Publish a monthly cost per team and per pipeline. Behaviour changes once costs are visible.
- **Guardrails**: auto-suspend, query timeouts, maximum bytes billed per query (BigQuery `maximum_bytes_billed`), resource monitors with alerts at 80% of budget.
- **Find the top queries**: usually 5% of queries cause most of the cost. Optimize them with partition filters, incremental models, materialized aggregates or caching in BI tools.
- **Storage tiers**: move old raw data to infrequent-access or archive classes through lifecycle rules, and compact small files.
- **Right-size compute**: autoscaling Spark with dynamic allocation, spot or preemptible instances for fault-tolerant batch work (often 60–90% cheaper), and single-node engines for medium data (Chapter 2).
- **Unit economics**: track cost per pipeline run, per dashboard and per TB processed, and watch the trends.

## Data for machine learning

ML has specific needs (Books 10 and 31):

- **Point-in-time correctness.** Training features must use only information available at prediction time. Joining labels with the **current** customer profile leaks future information. For example, "has churned" is reflected in "account closed" fields. Use as-of joins on event timestamps.
- **Feature stores** (Feast, Tecton, Databricks and Vertex feature stores) define features once and serve them consistently in two places: from the offline store (lake tables) for training, with point-in-time joins, and from the online store (Redis, DynamoDB) for low-latency inference. This avoids **training–serving skew**, where features are computed differently in Python notebooks and in the production service.
- **Dataset versioning and reproducibility**: Iceberg snapshots, Delta versions, lakeFS or DVC record exactly which data trained a model.
- **Unstructured data and AI pipelines**: documents, images and audio flow through parsing, chunking, embedding and indexing into vector stores (Book 10). These pipelines need the same orchestration, idempotency, lineage and access control as tabular pipelines. A chunk's permissions must follow its source document's permissions.

```sql
-- point-in-time correct training set: each label joined with the latest features *before* its timestamp
SELECT l.customer_id, l.label_time, l.churned,
       f.orders_90d, f.avg_order_value_90d, f.support_tickets_30d
FROM labels l
ASOF JOIN customer_features f
  ON l.customer_id = f.customer_id AND l.label_time >= f.feature_time;    -- DuckDB / Snowflake-style ASOF join
```

## A maturity path

1. **Start simple**: one warehouse or DuckDB over Parquet, managed ingestion connectors, dbt, one orchestrator, basic tests, and a few well-defined metrics.
2. **Make it reliable**: CDC for core databases, idempotent pipelines, freshness and volume monitoring, ownership of every table, and CI for dbt.
3. **Make it governed**: catalog, lineage, PII tagging with masking, retention automation, erasure workflows, cost attribution.
4. **Scale it**: lakehouse with open table formats for large data and multiple engines, streaming where freshness matters, data products and contracts per domain, feature stores for ML.

Adopt each layer when its problem is real. A team of five does not need data mesh, three engines and a feature store.

!!! summary "Chapter summary"
    - A data platform flows from sources through ingestion, open storage and engines to BI, data science, ML and operational uses, with orchestration, quality, lineage, governance and cost cutting across.
    - Centralized teams bottleneck at scale; data mesh distributes ownership of data products on a self-serve platform with federated governance.
    - Catalogs and OpenLineage-based lineage make data discoverable and changes analysable.
    - Least-privilege roles, column masking, row-level security, tag-based policies, encryption, auditing and credential vending secure data.
    - Privacy laws (GDPR, DPDP, CCPA) require minimization, retention, erasure, consent and localization, implemented with pseudonymization, crypto-shredding, aggregation thresholds, differential privacy and synthetic data.
    - Control cost with attribution, guardrails, top-query optimization, storage tiers, right-sized and spot compute; ML needs point-in-time correctness, feature stores and dataset versioning.

!!! summary "Book 28 summary"
    You can now explain why analytics needs columnar storage and how Parquet's encodings, statistics and partitioning make queries fast; design star schemas with correct grains and slowly changing dimensions; run and tune distributed batch jobs in Spark (shuffles, broadcast joins, skew, spills) and know when a single-node engine suffices; choose between warehouses and lakehouses and use Iceberg's snapshots, MERGE and maintenance; build event-time stream processing with watermarks, windows, keyed state and exactly-once checkpoints; build tested, idempotent ELT pipelines with CDC, dbt and orchestrators backed by data quality checks and contracts; and run a governed, privacy-respecting, cost-controlled data platform that also serves ML. Next: **Book 29 — UI/UX Design for Engineers**.

!!! exercise "Exercises"
    1. Draw your organization's data architecture as it is today and mark gaps in ownership, quality checks, lineage and access control.
    2. Set up OpenLineage with Airflow and dbt (Marquez backend) and trace a dashboard metric back to its source columns.
    3. Implement tag-based column masking for PII in a warehouse or with views in PostgreSQL, and test it with two roles.
    4. Design an erasure workflow that removes one user's data from raw, curated and mart tables, snapshots and backups within 30 days; implement crypto-shredding for one table.
    5. Build a point-in-time-correct training dataset with an ASOF join and show how a naive join leaks future information.
