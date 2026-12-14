# Stream Processing: Event Time, Windows, State and Exactly-Once

## The problem

Fraud detection must flag a card used in two countries within ten minutes. A delivery app must show restaurants' live order counts. Ads billing must count clicks per campaign per minute, correctly, even though some phones send events hours late after regaining connectivity. Batch jobs that run nightly cannot do any of this. Stream processing computes continuously over unbounded data. Its difficulties are time, state and correctness under failures.

## First principle: a stream processor maintains state that is updated by each event and produces results continuously; correct results require reasoning in event time with watermarks for lateness, and fault tolerance requires checkpointing state consistently with input positions and output commits

## Streams and the log

The foundation is a durable, partitioned, replayable log, usually Kafka (Book 22, Chapter 6), or Pulsar, Kinesis, Redpanda or Pub/Sub. Producers append events. Stream processors consume them, keep state, and emit results to other topics, databases or serving stores. Because the log is replayable, a processor can be restarted from a position, or a new version can **reprocess history**. This is the Kappa architecture: one streaming code path, with replay used instead of a separate batch path. The older **Lambda architecture** ran batch and streaming paths in parallel and merged the results, which meant maintaining two implementations of the same logic.

## Time

| Time | Meaning |
|---|---|
| **Event time** | When the event actually happened (a timestamp in the event, set by the device or service) |
| **Ingestion time** | When the event reached the log |
| **Processing time** | When the processor handles it |

They differ because of network delays, offline mobile clients, retries, backlogs and reprocessing. Computing "clicks per minute" by processing time gives wrong answers whenever there is lag, and completely wrong answers when replaying history. Correct analytics use **event time**.

### Watermarks

Events arrive out of order, so when can a processor finalize the window 10:00–10:01? A **watermark** is the processor's assertion that no more events with timestamps earlier than W are expected. A common strategy is **bounded out-of-orderness**: watermark = maximum event time seen − allowed delay (for example 30 seconds). When the watermark passes 10:01, the window fires.

```text
events arrive (event time):  10:00:05  10:00:40  10:00:20  10:01:10  10:00:55(late?)  10:01:45
max seen:                    10:00:05  10:00:40  10:00:40  10:01:10  10:01:10         10:01:45
watermark (max − 30 s):      09:59:35  10:00:10  10:00:10  10:00:40  10:00:40         10:01:15 → window [10:00, 10:01) fires
```

The event at 10:00:55 arrived while the watermark was 10:00:40, so it is still in time. Events arriving after the window has fired are **late**. You can drop them, send them to a side output for correction, or keep the window state for an **allowed lateness** period and emit updated results. Downstream systems must then handle updates, for example by upserting results by window key.

The trade-off is latency against completeness. A larger delay produces more complete results, emitted later. Idle partitions stall watermarks, because the watermark is the minimum across inputs. Configure idleness detection so that one quiet partition does not hold back every window.

## Windows

| Window | Definition | Example |
|---|---|---|
| **Tumbling** | Fixed size, non-overlapping | Clicks per campaign per minute |
| **Sliding (hopping)** | Fixed size, advancing by a smaller step; events belong to several windows | Average latency over 5 minutes, updated every 30 s |
| **Session** | Groups events separated by gaps shorter than a timeout; variable length per key | User sessions with 30-minute inactivity gap |
| **Global + triggers** | Custom firing logic | "Emit when 100 events or 1 minute" |

## Apache Flink

**Flink** is the most capable open-source stream processor and is widely used: Alibaba, Uber, Netflix, Stripe, and the managed offerings from Confluent and AWS. It processes events one at a time with low latency, keeps large keyed state, and provides exactly-once state consistency.

```java
DataStream<Click> clicks = env.fromSource(kafkaSource, 
        WatermarkStrategy.<Click>forBoundedOutOfOrderness(Duration.ofSeconds(30))
                .withTimestampAssigner((c, ts) -> c.eventTimeMillis())
                .withIdleness(Duration.ofMinutes(1)),
        "clicks");

DataStream<CampaignCount> perMinute = clicks
        .keyBy(Click::campaignId)
        .window(TumblingEventTimeWindows.of(Duration.ofMinutes(1)))
        .allowedLateness(Duration.ofMinutes(10))
        .sideOutputLateData(lateTag)
        .aggregate(new CountAggregate(), new AttachWindowInfo());

perMinute.sinkTo(jdbcUpsertSink);      // upsert by (campaign_id, window_start) so late updates overwrite
```

Flink SQL expresses the same logic declaratively:

```sql
CREATE TABLE clicks (
  campaign_id STRING, user_id STRING, ts TIMESTAMP(3),
  WATERMARK FOR ts AS ts - INTERVAL '30' SECOND
) WITH ('connector' = 'kafka', 'topic' = 'clicks', 'format' = 'avro-confluent', ...);

SELECT campaign_id, window_start, window_end, COUNT(*) AS clicks
FROM TABLE(TUMBLE(TABLE clicks, DESCRIPTOR(ts), INTERVAL '1' MINUTE))
GROUP BY campaign_id, window_start, window_end;
```

### Keyed state

Operators keep state per key: counts, last-seen locations, session data, ML features. Flink stores it in memory (heap state backend) or in **RocksDB** on local disk, with incremental checkpoints. RocksDB supports state far larger than memory, in the terabytes across a cluster. Set **state TTL** on keys that go inactive, or state grows forever.

The fraud example is keyed state plus timers:

```java
class TwoCountriesDetector extends KeyedProcessFunction<String, CardTxn, Alert> {
    private ValueState<CardTxn> last;                       // per card

    @Override public void open(OpenContext ctx) {
        var desc = new ValueStateDescriptor<>("last", CardTxn.class);
        desc.enableTimeToLive(StateTtlConfig.newBuilder(Duration.ofHours(1)).build());
        last = getRuntimeContext().getState(desc);
    }

    @Override public void processElement(CardTxn txn, Context ctx, Collector<Alert> out) throws Exception {
        CardTxn prev = last.value();
        if (prev != null && !prev.country().equals(txn.country())
                && Math.abs(txn.eventTime() - prev.eventTime()) < Duration.ofMinutes(10).toMillis()) {
            out.collect(new Alert(txn.cardId(), prev, txn));
        }
        last.update(txn);
    }
}
```

### Checkpoints and exactly-once

Flink periodically takes **distributed snapshots**, using the Chandy–Lamport-style asynchronous barrier snapshotting algorithm:

1. The job manager injects **checkpoint barriers** into all sources. The sources record their positions, such as Kafka offsets.
2. Barriers flow through the dataflow with the events. When an operator has received the barrier from all its inputs, it snapshots its state asynchronously to durable storage (S3) and forwards the barrier.
3. When every sink acknowledges, the checkpoint is complete. It is a consistent cut: source offsets plus all operator state.

On failure, Flink restarts from the last completed checkpoint. It rewinds the sources to the stored offsets and restores state. Every event affects the state **exactly once**, even though some events are processed twice.

**End-to-end exactly-once** also needs the sinks to cooperate:

- **Transactional sinks** using two-phase commit: Flink's Kafka sink writes inside a Kafka transaction and commits it only when the checkpoint completes. Downstream consumers must use `isolation.level=read_committed`. Output then becomes visible only at checkpoint intervals, so latency ≈ checkpoint interval.
- **Idempotent sinks**: upserts keyed by a deterministic ID (`campaign_id, window_start`). Replaying produces the same rows, which gives effectively-once results without transactions. This is often simpler and lower-latency.

**Savepoints** are manually triggered snapshots used for upgrades. To deploy a new version of a job, stop it with a savepoint and start the new version from it. That requires stable operator IDs (`.uid("dedupe-clicks")`) and compatible state schemas.

## Kafka Streams and other options

| System | Model | Use |
|---|---|---|
| **Kafka Streams** | Library inside your Java app; state in local RocksDB backed by changelog topics; exactly-once via Kafka transactions | Stream processing inside microservices without a separate cluster |
| **Spark Structured Streaming** | Micro-batches (or continuous mode); same DataFrame API as batch | Teams already on Spark/Databricks; latency of seconds acceptable |
| **ksqlDB, RisingWave, Materialize** | Streaming SQL databases maintaining incrementally updated materialized views | Real-time views queried with SQL |
| **Apache Beam** | Unified programming model; runs on Dataflow, Flink, Spark | Portability; Google Cloud Dataflow |
| **Cloud services** | Kinesis Data Analytics (Managed Flink), Dataflow, Confluent Flink | Managed operations |

## Streaming joins

- **Stream–table (enrichment) join**: enrich each order event with the customer's current tier, using a table that a changelog stream keeps up to date (a compacted topic of customer changes). It must be **temporal**: join with the version valid at the event's time, not the current version, so that reprocessing gives the same results.
- **Stream–stream window join**: match `PaymentAuthorized` with `OrderPlaced` events for the same order ID within 15 minutes. Both sides are buffered in state for the window.
- **Lookup join** against an external database: simple, but it adds latency and load, and results are not reproducible. Use asynchronous I/O and caching.

## Operating streaming jobs

Monitor these signals:

| Signal | Meaning |
|---|---|
| **Consumer lag** (records and time) | Processing is falling behind input; the key SLO for streaming |
| **Backpressure** | A slow operator or sink is throttling upstream operators (Flink UI shows busy/backpressured ratios) |
| **Checkpoint duration and size** | Growing checkpoints → state growth; failing checkpoints → no recovery point |
| **Watermark lag** | Event-time progress stalled (idle sources, skewed partitions) |
| **Late-event rate** | Allowed delay too small, or upstream clocks wrong |

Scaling is bounded by Kafka partition counts. You cannot have more parallel consumers than partitions, so choose partition counts with growth in mind (Book 22). Hot keys cause skew, exactly as in batch processing. Mitigate with pre-aggregation or key salting followed by a second aggregation stage.

!!! summary "Chapter summary"
    - Stream processors maintain state over replayable logs; Kappa (replay one streaming path) replaced Lambda (separate batch and stream paths) in many designs.
    - Use event time; watermarks (max seen − allowed delay) decide when windows fire; handle late data with side outputs or allowed lateness plus upserts; configure idleness.
    - Tumbling, sliding, session and custom-triggered windows cover most aggregations.
    - Flink provides keyed state (heap or RocksDB, with TTL), timers, SQL, and exactly-once state via barrier checkpoints; end-to-end exactly-once needs transactional or idempotent sinks; savepoints enable upgrades.
    - Kafka Streams, Spark Structured Streaming, streaming databases and Beam are alternatives; joins must be temporal for reproducible results.
    - Operate with consumer lag, backpressure, checkpoint, watermark and late-event metrics; scale with partitions and handle hot keys.

!!! exercise "Exercises"
    1. Write a Flink SQL job that counts events per key per minute in event time with a 30-second watermark; send out-of-order and late events and observe results.
    2. Implement the two-countries fraud detector with keyed state and TTL, and test it with Flink's test harness.
    3. Configure a transactional Kafka sink, kill the job mid-stream, and verify with a `read_committed` consumer that no duplicates appear.
    4. Upgrade a stateful job through a savepoint after adding a new field to its state.
    5. Create a skewed key distribution, observe backpressure in the Flink UI, and fix it with two-stage aggregation.
