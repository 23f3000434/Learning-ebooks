# Profiling and Benchmarking Java: JFR, async-profiler and JMH

## Where we are

Chapter 4 covered the runtime's mechanisms. This chapter covers measuring them in real Java services: starting from outside metrics (Book 07, Chapter 2), Java Flight Recorder for low-overhead production recording, async-profiler for CPU, allocation and lock profiling with flame graphs, and JMH for microbenchmarks that avoid the traps of Book 16, Chapter 8.

Ideas this chapter uses:

- **Flame graph**: a visualisation of sampled stacks, wide frames using more time (Book 07, Chapter 2).
- **Safepoint bias**: profilers that sample only at JVM safepoints give misleading results.
- **Dead-code elimination and warm-up**: the main traps in microbenchmarks (Book 16, Chapter 8; Book 25, Chapter 6).

## The problem

An endpoint takes 180 ms. A developer suspects JSON serialization and spends two days hand-optimizing it; the endpoint still takes 175 ms, because 140 ms was spent waiting for a database connection from an exhausted pool. Another developer "proves" with a `System.nanoTime()` loop that a new algorithm is 40× faster; the JIT had removed the benchmark's work entirely. Performance work in Java needs profilers that show where time actually goes and benchmarks that the JIT cannot fool.

## First principle: measure the whole system first, then profile the process to find where time and allocations go, and benchmark small pieces only with a harness that controls warm-up, dead-code elimination and measurement noise

## Start from the outside

Before profiling, use the methods from Book 07 and Book 18 to find which **resource** is the bottleneck:

- **Request latency breakdown** from distributed traces (OpenTelemetry spans for database, HTTP and cache calls). If most time is spent in downstream calls, profiling the JVM's CPU will not help.
- **USE metrics** for CPU, memory, connection pools (HikariCP's `hikaricp_connections_pending`), thread pools and GC (`jvm_gc_pause_seconds`).
- **Thread dumps** for a quick sampling profile: take 3–5 with `jcmd <pid> Thread.print` a few seconds apart. Many threads stuck in the same frame, such as `HikariPool.getConnection` or `SocketInputStream.read`, point to the bottleneck immediately.

## Java Flight Recorder (JFR)

**JFR** is built into the JVM. It records events with very low overhead: about 1% with the default settings, which makes it safe to run continuously in production. Events cover:

- CPU samples (method profiling);
- allocations (sampled);
- GC phases and pauses;
- lock contention (`jdk.JavaMonitorEnter`, `jdk.ThreadPark`);
- file and socket I/O above thresholds;
- exceptions thrown;
- class loading, JIT compilation, deoptimization;
- safepoints;
- virtual-thread pinning;
- container CPU and memory statistics.

```bash
# continuous recording from startup, keeping the last 6 hours / 500 MB
java -XX:StartFlightRecording=name=continuous,settings=default,maxage=6h,maxsize=500m,disk=true,dumponexit=true,filename=/recordings/app.jfr \
     -jar app.jar

# ad hoc 60-second profiling recording on a running JVM
jcmd <pid> JFR.start name=perf settings=profile duration=60s filename=/tmp/perf.jfr

# dump the continuous recording right after an incident
jcmd <pid> JFR.dump name=continuous filename=/tmp/incident.jfr
```

Analyse recordings with **JDK Mission Control** (JMC), which provides automated analysis, method profiles, allocation views, lock contention and GC timelines. Or use the `jfr` command-line tool:

```bash
jfr summary /tmp/perf.jfr
jfr print --events jdk.JavaMonitorEnter --stack-depth 10 /tmp/perf.jfr | head -50
jfr view hot-methods /tmp/perf.jfr          # Java 21+: built-in text views
jfr view allocation-by-site /tmp/perf.jfr
jfr view gc-pauses /tmp/perf.jfr
```

**Custom events** let your own code record domain-level timings that appear next to GC and lock events:

```java
@Name("com.acme.CheckoutPricing")
@Label("Checkout Pricing")
class PricingEvent extends jdk.jfr.Event {
    @Label("Cart Size") int cartSize;
    @Label("Rules Applied") int rules;
}

PricingEvent event = new PricingEvent();
event.begin();
var result = engine.price(cart);
event.cartSize = cart.size();
event.rules = result.rulesApplied();
event.commit();                    // near-zero cost when the event is disabled
```

JFR event streaming (`RecordingStream`, Java 14+) lets a service consume its own events in-process, for example to export GC pause or lock contention metrics.

## async-profiler

**async-profiler** is the most widely used open-source Java profiler. It samples using `perf_events` and AsyncGetCallTrace, so it sees both Java and native frames (JIT, GC, libc, the kernel). It avoids **safepoint bias**: profilers based on `Thread.getAllStackTraces` can only sample threads at safepoints, which makes some methods look hot and others invisible. Its output is **flame graphs** (Book 07).

```bash
# CPU profile for 30 s as an interactive HTML flame graph
asprof -d 30 -e cpu -f /tmp/cpu.html <pid>

# wall-clock profile: includes threads that are blocked or waiting, i.e. where requests spend time
asprof -d 30 -e wall -t -f /tmp/wall.html <pid>       # -t splits by thread

# allocation profile: who allocates the most bytes
asprof -d 30 -e alloc -f /tmp/alloc.html <pid>

# lock contention profile
asprof -d 30 -e lock -f /tmp/lock.html <pid>

# continuous low-overhead profiling as a Java agent, writing JFR format
java -agentpath:/opt/async-profiler/lib/libasyncProfiler.so=start,event=cpu,alloc,lock,file=/recordings/profile.jfr,loop=15m -jar app.jar
```

Choosing the event:

| Question | Event |
|---|---|
| Why is CPU high? | `cpu` (or `itimer` in containers without `perf_events` access) |
| Why is this request slow, including waiting? | `wall` with a thread filter |
| Why is GC busy? | `alloc` |
| Why are threads blocking each other? | `lock` |
| Which code causes cache misses or page faults? | Hardware events: `cache-misses`, `page-faults` |

In containers, `perf_events` may need `--cap-add SYS_ADMIN` or `kernel.perf_event_paranoid=1` on the host. Otherwise use `-e itimer`.

### Reading a profile: an example

A CPU flame graph of a checkout service shows these wide frames:

```text
42%  com.fasterxml.jackson.databind.ObjectMapper.<init>
       ← com.acme.checkout.PaymentClient.charge
18%  java.util.regex.Pattern.compile
       ← java.lang.String.replaceAll ← com.acme.checkout.Sanitizer.clean
11%  org.hibernate.engine...  (expected: database mapping)
```

Fixes:

- Create the `ObjectMapper` once and share it. It is thread-safe after configuration, and constructing one per call is expensive.
- Precompile the regex into a `static final Pattern`. `String.replaceAll` compiles its pattern on every call.

Both are one-line changes that remove 60% of CPU. Profiles regularly find problems like this, where guessing does not.

### Continuous profiling

Run profilers all the time across the fleet and keep the data, so that you can compare before and after a deploy and look at the exact minute of an incident. Options include Grafana Pyroscope, Datadog Continuous Profiler, Elastic Universal Profiling, and Parca (eBPF-based). Overhead is typically 1–3%.

!!! challenge "Checkpoint: a trustworthy microbenchmark"
    Write a JMH benchmark comparing `String.format`, string concatenation and `StringBuilder` for building a short message, with warm-up iterations, multiple forks and `Blackhole`. You are ready to continue if results include error margins, and you can explain what each JMH feature protects against.

## Benchmarking with JMH

Naive microbenchmarks are wrong because of:

- **Warm-up**: early iterations run interpreted or in C1.
- **Dead-code elimination**: unused results are removed.
- **Constant folding**: inputs known at compile time are precomputed.
- **Loop optimizations**: the benchmark loop itself is optimized away.
- **OSR artefacts**, **GC noise**, and **CPU frequency scaling**.

**JMH** (Java Microbenchmark Harness, from the OpenJDK team) handles these.

```java
@BenchmarkMode(Mode.AverageTime)
@OutputTimeUnit(TimeUnit.NANOSECONDS)
@Warmup(iterations = 5, time = 1)
@Measurement(iterations = 5, time = 1)
@Fork(value = 2, jvmArgs = {"-Xms2g", "-Xmx2g"})
@State(Scope.Thread)
public class SumBenchmark {

    @Param({"1000", "1000000"})
    int size;

    long[] values;
    List<Long> boxed;

    @Setup
    public void setup() {
        values = new Random(42).longs(size, 0, 1_000).toArray();
        boxed = Arrays.stream(values).boxed().toList();
    }

    @Benchmark
    public long loop() {
        long sum = 0;
        for (long v : values) sum += v;
        return sum;                                  // returning the result prevents dead-code elimination
    }

    @Benchmark
    public long primitiveStream() {
        return Arrays.stream(values).sum();
    }

    @Benchmark
    public long boxedStream() {
        return boxed.stream().mapToLong(Long::longValue).sum();
    }

    @Benchmark
    public void consumeExample(Blackhole bh) {
        for (long v : values) bh.consume(v * 31);    // when a method produces several values
    }
}
```

```bash
mvn archetype:generate -DarchetypeGroupId=org.openjdk.jmh -DarchetypeArtifactId=jmh-java-benchmark-archetype ...
mvn package && java -jar target/benchmarks.jar SumBenchmark -prof gc
```

The output looks like this (the numbers are illustrative of typical relative results; run it on your own hardware):

```text
Benchmark                     (size)  Mode  Cnt        Score       Error  Units
SumBenchmark.loop               1000  avgt   10       75.2   ±     1.1   ns/op
SumBenchmark.primitiveStream    1000  avgt   10       82.9   ±     2.3   ns/op
SumBenchmark.boxedStream        1000  avgt   10      910.4   ±    25.0   ns/op
SumBenchmark.loop            1000000  avgt   10   110312.0   ±  2100.0   ns/op
SumBenchmark.boxedStream     1000000  avgt   10  2450120.0   ± 51000.0   ns/op
SumBenchmark.boxedStream:gc.alloc.rate.norm  1000  avgt  10  ~0  B/op   (no new allocation: boxes already exist)
```

How to read the results:

- Always look at the **error** column. Differences inside the error margin are noise.
- `-prof gc` shows allocation per operation. Other profilers are `-prof perfasm` (hottest assembly with Linux perf), `-prof async` (async-profiler integration) and `-prof stack`.
- Run on quiet, dedicated hardware with frequency scaling controlled. Laptops on battery produce garbage numbers.
- A microbenchmark answers a narrow question. Confirm that the change matters with a profile of the real service under realistic load before shipping complicated code.

Common JMH mistakes:

- Benchmarking constants (`@Param` values or fields set in `@Setup` avoid this).
- Doing setup work inside the benchmark method.
- Using `@State(Scope.Benchmark)` for data mutated per thread.
- Writing your own loops inside `@Benchmark` (JMH already loops, and your loop gets unrolled or hoisted).
- Measuring with a single fork.

## Load testing a JVM service

Microbenchmarks measure nanoseconds. Services must be load-tested end to end (Book 07):

- Use open-model load generators that keep sending at a fixed arrival rate even when the service slows down, which avoids coordinated omission: Gatling, k6 with `constant-arrival-rate`, wrk2.
- **Warm up** the JVM before measuring, or report warm-up separately.
- Collect GC logs, JFR and latency histograms (HdrHistogram) during the test.
- Watch the dependency limits: connection pools, thread pools, database CPU.

## A performance investigation workflow

```text
1. Symptom: p99 of /checkout rose from 120 ms to 450 ms after the release.
2. Traces: time moved from "database" spans to the service's own span → the JVM itself is busier.
3. Metrics: CPU +40%, GC pause time ×3, allocation rate 600 MB/s → 2.1 GB/s.
4. async-profiler -e alloc on one instance: 55% of bytes from AuditLogger.serialize
   → a new feature serializes the entire cart to JSON on every request, even when audit is disabled.
5. Fix: check the log level before serializing, serialize only IDs.
6. Verify: allocation rate back to 650 MB/s, GC pauses normal, p99 125 ms. Add an allocation-rate alert.
```

## What comes next

The final chapter covers Java in production: Spring Boot internals, common framework traps, connection pools, containers and operational practices.

!!! summary "Chapter summary"
    - Start with traces, USE metrics and thread dumps to locate the bottleneck before profiling the JVM.
    - JFR records CPU, allocation, GC, lock, I/O, JIT and pinning events with ~1% overhead; run it continuously, dump on incidents, analyse with JMC or `jfr view`, and add custom events.
    - async-profiler samples without safepoint bias in cpu, wall, alloc and lock modes and produces flame graphs; continuous profiling keeps history across deploys.
    - JMH controls warm-up, dead-code elimination, constant folding and forking; read error margins and allocation per operation, and confirm with real-service profiles.
    - Load-test with open-model generators after warm-up while collecting GC logs, JFR and histograms; follow the symptom → traces → metrics → profile → fix → verify workflow.

!!! exercise "Exercises"
    1. Record a 60-second JFR profile of a service under load and use `jfr view hot-methods` and `jfr view allocation-by-site` to find the top three costs.
    2. Generate CPU and wall-clock flame graphs with async-profiler for the same endpoint and explain the difference.
    3. Write a naive `System.nanoTime()` benchmark that reports an impossible speed, then rewrite it in JMH and explain what the JIT removed.
    4. Add a custom JFR event around a business operation and view it in JMC alongside GC pauses.
    5. Run a 10-minute Gatling or k6 constant-arrival-rate test and correlate p99 latency spikes with GC log pauses.

!!! quiz "Quiz"
    1. Why is a naive `System.nanoTime()` loop benchmark often wrong in Java?
    2. What does async-profiler do differently from older Java profilers?
    3. What would you record with JFR during a production latency incident?
    4. A flame graph shows most time in `java.util.regex`. What would you check?
    5. Why should benchmarks run in several forked JVMs?
