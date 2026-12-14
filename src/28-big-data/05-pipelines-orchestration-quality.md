# Data Pipelines: Ingestion, CDC, dbt, Orchestration and Data Quality

## The problem

The revenue dashboard shows ₹4.2 crore for yesterday. Finance's spreadsheet says ₹3.9 crore. An investigation finds three causes:

- An upstream service renamed a column and the pipeline silently filled it with nulls.
- A retried job loaded one hour of data twice.
- The dashboard and the spreadsheet define "revenue" differently.

Data engineering is mostly about preventing exactly these failures. Data has to move reliably, transformations have to be versioned and tested, jobs have to be orchestrated and idempotent, and quality has to be measured before anyone makes a decision with the numbers.

## First principle: treat data pipelines as software — versioned, tested, idempotent and observable — and treat datasets as products with owners, contracts and quality checks

## ETL versus ELT

- **ETL** (extract, transform, load): transform data before loading it into the warehouse. This was traditional when warehouse compute was expensive and fixed.
- **ELT** (extract, load, transform): load raw data first, then transform it inside the warehouse or lakehouse with SQL. This is the modern default. Raw data is preserved for reprocessing, transformations are SQL that analysts can read and review, and warehouse compute scales.

Typical layers (medallion naming in parentheses):

```text
sources ─► raw / staging (bronze): exact copies, append-only, with load metadata
        ─► cleaned / conformed (silver): typed, deduplicated, standardized, joined keys
        ─► marts (gold): facts, dimensions, aggregates for specific business uses
        ─► semantic layer / BI / ML features / reverse ETL to operational tools
```

## Ingestion

| Source | Method | Tools |
|---|---|---|
| SaaS APIs (Salesforce, Stripe, HubSpot) | Managed connectors with incremental sync by cursor (updated_at) | Fivetran, Airbyte, dlt, Meltano |
| Operational databases | **Change data capture** from the transaction log | Debezium, AWS DMS, Fivetran HVR, Datastream |
| Application events | SDKs → collector → Kafka → lake | Segment/RudderStack, Snowplow, custom producers |
| Files from partners | SFTP/S3 drops, validated on arrival | Custom jobs, cloud functions |
| Logs and metrics | Agents → pipelines | Vector, Fluent Bit, OpenTelemetry Collector |

### Change data capture

Polling with `SELECT * FROM orders WHERE updated_at > :last_run` misses deletes. It also misses rows whose `updated_at` was not set correctly, and it loads the database with repeated queries. **Log-based CDC** reads the database's replication log instead (PostgreSQL logical decoding, MySQL binlog) and emits every insert, update and delete in commit order. This happens with low latency and almost no query load (Book 22, Chapter 6).

A Debezium change event (simplified):

```json
{
  "op": "u",
  "ts_ms": 1772359512345,
  "source": { "db": "shop", "table": "orders", "lsn": 2843349208, "txId": 99812 },
  "before": { "id": 81234, "status": "created", "amount_cents": 249900 },
  "after":  { "id": 81234, "status": "paid",    "amount_cents": 249900 }
}
```

CDC events land in Kafka and are then applied to lake tables with `MERGE`, ordered by log position (LSN). An Iceberg or Delta table then mirrors the source table with minutes of delay. Practical requirements:

- **Initial snapshot**: Debezium snapshots existing rows, then streams changes from a consistent position.
- **Replication slots** in PostgreSQL retain WAL until the consumer confirms it. A stopped consumer makes WAL grow until the database disk fills. Monitor slot lag and set `max_slot_wal_keep_size`.
- **Schema changes** in the source flow through. Pair CDC with schema registry rules and data contracts (below).
- **The outbox pattern** gives cleaner integration events than raw table CDC (Book 22, Chapter 4). Raw CDC exposes internal table structure to every consumer.

## Transformations with dbt

**dbt** (data build tool) is the standard way to manage SQL transformations. Each model is a `SELECT` statement in a file. dbt compiles references between models into a dependency graph and materializes each model as a view, a table or an incremental table. It also runs tests and generates documentation and lineage.

```sql
-- models/staging/stg_orders.sql
with source as (
    select * from {{ source('shop', 'orders') }}
),
renamed as (
    select
        id                                   as order_id,
        customer_id,
        lower(status)                        as status,
        amount_cents / 100.0                 as amount,
        currency,
        created_at at time zone 'UTC'        as created_at_utc,
        _loaded_at
    from source
    where _deleted is not true
)
select * from renamed
```

```sql
-- models/marts/fct_daily_revenue.sql
{{ config(materialized='incremental', unique_key=['order_date', 'country'], on_schema_change='fail') }}

select
    date(o.created_at_utc)              as order_date,
    c.country,
    sum(o.amount) filter (where o.status = 'paid')     as gross_revenue,
    sum(r.amount)                                      as refunds,
    count(distinct o.order_id)                         as orders
from {{ ref('stg_orders') }} o
join {{ ref('dim_customers') }} c using (customer_id)
left join {{ ref('stg_refunds') }} r using (order_id)
{% if is_incremental() %}
where o.created_at_utc >= (select max(order_date) - interval '3 days' from {{ this }})   -- reprocess a lookback window for late data
{% endif %}
group by 1, 2
```

```yaml
# models/marts/schema.yml
models:
  - name: fct_daily_revenue
    description: "Paid revenue and refunds per day and customer country, in INR."
    columns:
      - name: order_date
        tests: [not_null]
      - name: gross_revenue
        tests:
          - not_null
          - dbt_utils.accepted_range: { min_value: 0 }
    tests:
      - dbt_utils.unique_combination_of_columns:
          combination_of_columns: [order_date, country]
```

```bash
dbt build --select +fct_daily_revenue      # run upstream models and tests in dependency order
dbt build --select state:modified+ --defer --state prod-manifest/   # CI: build only changed models and their dependents
dbt docs generate                          # documentation site with lineage graph
```

Practices:

- Version control everything, review changes in pull requests, run CI on every PR against a development schema or with **Slim CI** (changed models only, deferring the rest to production).
- **Incremental models** must handle late-arriving data with a lookback window, and must be idempotent through `unique_key` merges.
- `dbt snapshot` implements SCD type 2 (Chapter 1).
- Define metrics once in the semantic layer, so that every dashboard uses the same definition of "revenue". That fixes the third cause in the problem statement.

## Orchestration

An orchestrator schedules jobs, runs them in dependency order, retries failures, backfills history, and shows status.

| Orchestrator | Model |
|---|---|
| **Apache Airflow** | DAGs of tasks in Python; schedules by data interval; huge ecosystem of operators; Airflow 3 (2025) added DAG versioning and asset-driven scheduling |
| **Dagster** | Software-defined **assets** (tables, files, models) with dependencies, partitions and checks; strong local development and lineage |
| **Prefect** | Python-native flows and tasks, dynamic workflows |
| **Cloud and others** | AWS Step Functions, Google Cloud Composer (managed Airflow), Argo Workflows on Kubernetes, Temporal for application workflows |

An Airflow DAG:

```python
from airflow.sdk import dag, task
from pendulum import datetime

@dag(schedule="@daily", start_date=datetime(2026, 1, 1, tz="UTC"), catchup=True, max_active_runs=3,
     default_args={"retries": 3, "retry_delay": 300})
def daily_revenue():

    @task
    def extract_orders(data_interval_start=None, data_interval_end=None):
        # load exactly the logical interval [start, end) — never "now" — so reruns and backfills are deterministic
        return load_orders(start=data_interval_start, end=data_interval_end,
                           target=f"raw.orders/date={data_interval_start:%Y-%m-%d}")    # overwrite partition

    @task
    def run_dbt(_):
        run("dbt build --select +fct_daily_revenue")

    @task
    def check_freshness_and_publish(_):
        assert_row_count_within("marts.fct_daily_revenue", tolerance=0.3)

    check_freshness_and_publish(run_dbt(extract_orders()))

daily_revenue()
```

Rules that prevent most orchestration incidents:

- **Idempotent tasks** that overwrite deterministic partitions (Chapter 2). This fixes the second cause in the problem statement, the hour loaded twice.
- **Logical dates**, not wall-clock time, so that backfills reproduce history.
- **Orchestrators orchestrate.** Heavy computation runs in Spark, the warehouse or containers, not inside Airflow workers.
- Use **sensors and asset-based triggers** for cross-DAG dependencies instead of guessing a delay ("run at 3 a.m. because upstream usually finishes by 2").
- Alert on failures and on **SLA misses**. A job that has not run is as bad as one that failed.

## Data quality and observability

Data fails in ways code does not: values change meaning, sources send nulls, volumes drop silently. Test the data in several layers:

| Check | Example |
|---|---|
| Schema | Expected columns and types present; fail on unexpected changes |
| Freshness | `max(_loaded_at)` within 2 hours |
| Volume | Today's row count within ±30% of the trailing 7-day median for that weekday |
| Uniqueness / keys | `order_id` unique; foreign keys resolve |
| Validity | `amount >= 0`; `status in (...)`; currency codes valid |
| Distribution | Null rate of `country` < 1%; mean amount within historical bounds |
| Reconciliation | Warehouse revenue for yesterday matches the payment provider's settlement report within 0.1% |

Tools: dbt tests, Great Expectations, Soda, Dagster asset checks, and data observability platforms such as Monte Carlo, Elementary and Bigeye. These learn normal volumes and distributions and alert on anomalies.

Where to stop bad data:

- **Circuit breakers**: failing critical checks blocks publication of downstream tables, so dashboards show yesterday's correct data rather than today's wrong data.
- **Write–audit–publish**: write to a staging branch or table, audit it, then atomically publish. Iceberg branches and Nessie make this a metadata operation.
- **Quarantine** invalid records with the reason, instead of dropping them silently.

## Data contracts

The first failure in the problem statement, the renamed column, happened because producers did not know who depended on their data. A **data contract** is an agreement, stored as code, between a data producer and its consumers. It specifies:

- the schema;
- semantics (what each field means and its units);
- quality expectations;
- freshness SLA;
- ownership;
- the change process.

```yaml
# contracts/orders.v2.yaml
dataset: shop.orders
owner: team-checkout
version: 2.1.0
schema:
  - { name: order_id,     type: bigint,    required: true, unique: true }
  - { name: amount_cents, type: bigint,    required: true, description: "Total charged, minor units, incl. tax" }
  - { name: currency,     type: string,    required: true, pattern: "^[A-Z]{3}$" }
  - { name: status,       type: string,    enum: [created, paid, refunded, cancelled] }
  - { name: created_at,   type: timestamp, required: true, description: "UTC" }
quality:
  freshness: { max_delay: 15m }
  volume: { min_rows_per_hour: 100 }
change_policy: "Breaking changes require a new major version and 30 days of parallel publication."
```

Contracts are enforced in the producer's CI (schema checks against the registry and the contract) and at ingestion. Backward-compatibility rules for evolving them are in Book 27, Chapter 5. The Open Data Contract Standard (ODCS) provides a common format.

## Reverse ETL and operational analytics

Warehouse data increasingly flows back into operational tools. Customer scores go to the CRM, audience segments to ad platforms, and usage data to billing. Reverse ETL tools (Hightouch, Census) do this by syncing warehouse tables to SaaS APIs. Treat these syncs as production integrations, with monitoring and contracts, because a broken sync can email the wrong customers.

!!! summary "Chapter summary"
    - ELT loads raw data then transforms in the warehouse through staging, conformed and mart layers.
    - Ingest SaaS with incremental connectors, databases with log-based CDC (Debezium; watch replication slots and schema changes), and events through collectors into Kafka.
    - dbt manages SQL models as a tested, documented dependency graph; incremental models need lookback windows and unique keys; Slim CI builds changed models; snapshots implement SCD 2; metrics live in a semantic layer.
    - Orchestrators (Airflow, Dagster, Prefect) run idempotent, logical-date tasks with retries, backfills, asset triggers and SLA alerts, delegating heavy compute.
    - Test schema, freshness, volume, keys, validity, distributions and reconciliations; stop bad data with circuit breakers, write–audit–publish and quarantine.
    - Data contracts define schema, semantics, quality, freshness, ownership and change policy between producers and consumers.

!!! exercise "Exercises"
    1. Set up Debezium with PostgreSQL and Kafka locally, update and delete rows, and apply the change events to an Iceberg or DuckDB table with MERGE.
    2. Build a dbt project with staging, intermediate and mart models for orders and refunds, with tests and a generated lineage graph.
    3. Make an incremental dbt model correct under late-arriving data and prove it by loading events out of order.
    4. Write an Airflow or Dagster pipeline that backfills 30 days idempotently; run the backfill twice and compare results.
    5. Write a data contract for one of your datasets and add a CI check that fails when a producer's schema change would break it.
