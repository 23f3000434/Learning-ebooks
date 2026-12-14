# Spring Boot Internals and Running Java in Production

## Where we are

Chapters 1–5 covered the language and runtime. This final chapter covers the framework most Java backends use and how to run it: the Spring application context and dependency injection, proxies (and why `@Transactional` sometimes does nothing), JPA and Hibernate traps such as N+1 queries (Book 05, Chapter 4), connection pool sizing with HikariCP, start-up time, and Java in containers with observability.

Ideas this chapter uses:

- **Dependency injection**: a framework creating objects and supplying their dependencies.
- **Proxy**: an object wrapping another to add behaviour (transactions, caching) around method calls.
- **Connection pool**: a fixed set of reusable database connections (Book 05, Chapter 4; Book 21, Chapter 7).

## The problem

Spring Boot runs a large share of the world's Java backends, and most of its behaviour feels like magic until it breaks:

- `@Transactional` silently does nothing when a method calls another method in the same class.
- An endpoint issues 101 SQL queries for one page.
- A service takes 40 seconds to start and gets killed by its liveness probe.
- Pods are OOM-killed even though the heap looks fine.

All of these follow from how Spring builds objects and proxies, how JPA loads data, and how the JVM behaves in containers.

## First principle: Spring is a container that creates and wires objects (beans) from configuration and wraps them in proxies to add behaviour; understanding when proxies apply and what auto-configuration created explains almost every Spring surprise

## The application context and dependency injection

On startup, Spring Boot:

1. Creates an `ApplicationContext`.
2. **Scans** packages under the main class for `@Component`, `@Service`, `@Repository`, `@Controller` and `@Configuration` classes.
3. Applies **auto-configuration**.
4. Builds a graph of **bean definitions**.
5. Instantiates singletons in dependency order, injecting dependencies, then runs post-processors that may wrap beans in proxies.

```java
@Service
public class CheckoutService {
    private final PaymentClient payments;
    private final OrderRepository orders;

    public CheckoutService(PaymentClient payments, OrderRepository orders) {   // constructor injection
        this.payments = payments;
        this.orders = orders;
    }
}
```

Prefer constructor injection over field injection (`@Autowired` on fields):

- dependencies are explicit and can be `final`;
- the class can be tested without Spring;
- dependency cycles fail fast at startup instead of being hidden.

**Bean scopes**:

- `singleton` (the default): one instance per context. It must be thread-safe, so do not keep request state in fields.
- `prototype`: a new instance per injection.
- `request` and `session`: one instance per web request or session, accessed through scoped proxies.

### Auto-configuration

Spring Boot's starters add libraries, and **auto-configuration** classes create beans **conditionally**:

```java
@AutoConfiguration
@ConditionalOnClass(DataSource.class)                    // only if the JDBC classes are on the class path
@EnableConfigurationProperties(DataSourceProperties.class)
public class DataSourceAutoConfiguration {
    @Bean
    @ConditionalOnMissingBean                            // only if the application did not define its own
    DataSource dataSource(DataSourceProperties props) { ... }
}
```

Auto-configurations are listed in `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports` inside each starter JAR. To see what was applied and why, run with `--debug`, or use the `/actuator/conditions` endpoint. It lists positive matches ("`@ConditionalOnClass` found `DataSource`") and negative ones. To change a behaviour, either set a property (`spring.datasource.hikari.maximum-pool-size=20`) or define your own bean, which makes `@ConditionalOnMissingBean` back off.

Configuration properties are bound with type checking and validation:

```java
@ConfigurationProperties(prefix = "payments")
@Validated
public record PaymentsProperties(
        @NotNull URI baseUrl,
        @DurationMin(millis = 50) Duration timeout,
        @Min(1) int maxRetries) {}
```

The properties come from `application.yml`, profile-specific files, environment variables (`PAYMENTS_BASE_URL`), and command-line arguments, in a documented precedence order.

## Proxies, and why `@Transactional` sometimes does nothing

`@Transactional`, `@Cacheable`, `@Async`, `@Retryable`, `@PreAuthorize` and method-level metrics are implemented with **proxies**: Spring injects a generated subclass (CGLIB) or an interface proxy (JDK dynamic proxy) that wraps each call with the extra behaviour.

```text
controller ──► [proxy: begin tx] ──► CheckoutService.placeOrder() ──► [proxy: commit/rollback]
```

Consequences:

- **Self-invocation bypasses the proxy.** If `placeOrder()` calls `this.saveAudit()`, which is annotated `@Transactional(propagation = REQUIRES_NEW)`, the call goes straight to the object, and no new transaction starts. Move the method to another bean, or restructure the code.
- `private` and `final` methods cannot be proxied with CGLIB, so annotations on them are ignored.
- By default, transactions **roll back only on unchecked exceptions** (`RuntimeException`, `Error`). A checked exception commits, unless you set `@Transactional(rollbackFor = Exception.class)`.
- Catching an exception inside the transactional method and not rethrowing it means the transaction commits. If an inner call marked it rollback-only, you get `UnexpectedRollbackException` at commit instead.
- `@Transactional(readOnly = true)` lets Hibernate skip dirty checking and lets routing data sources send the query to replicas.

**Propagation** decides how a transactional method joins existing transactions:

| Propagation | Behaviour |
|---|---|
| `REQUIRED` (default) | Join the current transaction or start one |
| `REQUIRES_NEW` | Suspend the current transaction and start an independent one (for audit logs that must persist even if the outer transaction rolls back); needs a second connection |
| `NESTED` | Savepoint inside the current transaction |
| `MANDATORY`, `SUPPORTS`, `NOT_SUPPORTED`, `NEVER` | Require, tolerate or forbid an existing transaction |

**Keep transactions short.** A transaction holds a database connection, and possibly locks, for its whole duration. Never call remote HTTP APIs inside a transaction. With a pool of 20 connections, 20 slow payment calls inside transactions freeze the entire service. Instead, split the work: do the remote call, then a short transaction, and coordinate with the outbox pattern (Book 22, Chapter 4).

## JPA and Hibernate: the N+1 problem and friends

```java
@Entity
class Order {
    @Id Long id;
    @ManyToOne(fetch = FetchType.LAZY) Customer customer;
    @OneToMany(mappedBy = "order") List<OrderLine> lines;      // collections are lazy by default
}

List<Order> orders = orderRepository.findByStatus(Status.PAID);   // 1 query
for (Order o : orders) {
    total += o.getLines().size();                                 // +1 query per order → N+1
}
```

With 100 orders, this runs 101 queries. Find N+1 problems by enabling SQL logging in tests, by counting queries per request (Hibernate statistics, `datasource-proxy`, or tests that assert query counts), or from traces that show many identical spans.

Fixes:

```java
// fetch join for this use case
@Query("select o from Order o join fetch o.lines where o.status = :status")
List<Order> findPaidWithLines(Status status);

// or an entity graph
@EntityGraph(attributePaths = {"lines", "customer"})
List<Order> findByStatus(Status status);

// or batch fetching: load lazy collections for many parents in one IN query
spring.jpa.properties.hibernate.default_batch_fetch_size=100

// or a DTO projection: select only what the page needs
@Query("select new com.acme.OrderSummary(o.id, o.total, c.name) from Order o join o.customer c where o.status = :status")
List<OrderSummary> summaries(Status status);
```

Other JPA rules:

- Make `@ManyToOne` and `@OneToOne` **LAZY** explicitly. They are EAGER by default and load whole graphs.
- Set `spring.jpa.open-in-view=false`. Open-in-view keeps the persistence session, and a connection, open during view rendering, so lazy loading can fire from the web layer.
- Write in batches: set `hibernate.jdbc.batch_size=50`, and use sequence-based IDs. `IDENTITY` IDs disable insert batching.
- Avoid loading whole entities for bulk updates. Use JPQL or SQL `UPDATE` statements, but note that they bypass the persistence context.
- Use pagination with stable sorting. For deep pages, use keyset pagination (Book 05) instead of `OFFSET`.
- For complex queries, plain SQL through **jOOQ** or Spring's `JdbcClient` is often clearer and faster than fighting the ORM.

!!! challenge "Checkpoint: find an N+1"
    Build a Spring Boot endpoint returning 50 orders with their customers via JPA, enable SQL logging, and count the queries. Then fix it with a fetch join or entity graph. You are ready to continue if the query count drops from 51 to 1 (or 2) and you can explain lazy loading's role.

## Connection pool sizing (HikariCP)

The default HikariCP pool size is 10. Larger is not better: the database has a limited number of cores and disks. A widely cited starting formula from the HikariCP and PostgreSQL communities is:

```text
connections ≈ (database cores × 2) + effective spindle count     (for SSD, roughly cores × 2 to × 3)
```

This number is shared by **all** application instances. With 20 pods × 20 connections = 400 connections, an 8-core PostgreSQL server is overwhelmed. Use a pooler (PgBouncer) or smaller per-pod pools (Book 21, Chapter 7).

Settings that matter:

```yaml
spring.datasource.hikari:
  maximum-pool-size: 15
  connection-timeout: 2000        # ms to wait for a connection before failing (default 30 s is far too long for APIs)
  max-lifetime: 1500000           # ms; keep below the database's or proxy's idle/connection timeouts
  leak-detection-threshold: 20000 # ms; logs a stack trace if a connection is held this long
```

Monitor `hikaricp_connections_active`, `pending` and `connection_acquire` time. Many pending requests with a modest database CPU usually means transactions hold connections too long, not that the pool is too small.

## The web layer

- **Servlet stack** (Spring MVC on Tomcat, Jetty or Undertow) with blocking code. Use virtual threads for I/O-heavy services (`spring.threads.virtual.enabled=true`, Chapter 3).
- **Reactive stack** (WebFlux on Netty). Use it for streaming and very high concurrency with reactive drivers; every library in the request path must be non-blocking.
- **HTTP clients**: `RestClient` (Spring 6.1+, synchronous, fluent) or `WebClient`. Always configure connect, read and response timeouts, and connection-pool limits. The defaults of some clients are infinite.
- **Validation and errors**: use `@Valid` on request bodies, and `@RestControllerAdvice` to map exceptions to RFC 9457 problem details (`ProblemDetail`).

## Running Java in containers

Since JDK 10 (and 8u191), the JVM reads cgroup limits and sizes its heap, GC threads and CPU count from them. A container-ready configuration:

```dockerfile
FROM eclipse-temurin:25-jre AS runtime
WORKDIR /app
COPY --from=build /workspace/app/target/app.jar app.jar
RUN useradd -r -u 10001 app
USER 10001
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=70 -XX:InitialRAMPercentage=70 \
  -XX:+UseG1GC -XX:+ExitOnOutOfMemoryError \
  -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps \
  -Xlog:gc*:file=/logs/gc.log:time,uptime:filecount=5,filesize=20m"
ENTRYPOINT ["java", "-jar", "app.jar"]
```

Checklist:

- **Memory**: set the container memory request equal to the limit. Heap at 60–75% of the limit, leaving room for metaspace, threads, code cache, direct buffers and native memory (Chapter 2). Verify with NMT under load.
- **CPU**: the JVM uses the CPU limit, rounded up, to size GC and JIT threads and `availableProcessors()`. With a limit below 2 CPUs, you get Serial GC by default (Chapter 4), and few compiler threads mean slow warm-up. Give JVM services at least 2 CPUs, or set `-XX:ActiveProcessorCount` and the collector explicitly. CPU throttling (CFS quota, Book 17) during startup slows warm-up dramatically. Some teams set no CPU limit, only a request.
- **Layered images**: Spring Boot's layered JARs (`java -Djarmode=tools -jar app.jar extract --layers --launcher`, or Buildpacks via `mvn spring-boot:build-image`) put dependencies in a separate image layer. Code-only changes then push a few MB instead of 100.
- **Startup and probes**: use a **startup probe** with enough time for the slowest start. The liveness probe should not run until startup completes. Readiness should become true only after caches are warm and dependencies are reachable (`/actuator/health/readiness`).
- **Graceful shutdown**: `server.shutdown=graceful` with `spring.lifecycle.timeout-per-shutdown-phase=20s` stops accepting requests and finishes in-flight ones. Combine it with a `preStop` sleep of a few seconds, so that the load balancer removes the pod first (Book 08). Kubernetes sends SIGKILL after `terminationGracePeriodSeconds` (30 s by default).

## Observability

Spring Boot Actuator plus Micrometer provide:

- `/actuator/health` (with liveness and readiness groups);
- `/actuator/prometheus` metrics: JVM memory, GC, threads, HTTP server and client latency histograms, HikariCP, Tomcat and executors;
- `/actuator/info`;
- tracing through Micrometer Tracing with OpenTelemetry export.

Expose actuator endpoints only on an internal management port (`management.server.port=8081`). Endpoints such as `heapdump`, `env` and `threaddump` leak secrets if public, and exposed actuators are a common real-world breach vector.

```yaml
management:
  server.port: 8081
  endpoints.web.exposure.include: health,info,prometheus
  endpoint.health.probes.enabled: true
  metrics.distribution.percentiles-histogram.http.server.requests: true
  tracing.sampling.probability: 0.1
```

Log in structured JSON (Spring Boot 3.4+ supports `logging.structured.format.console=ecs` or `logstash`), with trace IDs in every line.

## Native images

GraalVM **Native Image** compiles the application ahead of time into a native executable (`mvn -Pnative native:compile`, or `spring-boot:build-image` with the native profile).

- **Benefits**: startup in tens of milliseconds, a much lower memory footprint, and no warm-up. These suit CLIs, serverless functions and scale-to-zero services.
- **Costs**: long builds (minutes, several GB of RAM), a **closed-world assumption** (reflection, proxies and resources must be known at build time; Spring AOT generates this metadata, but some libraries need hints), and peak throughput often below JIT unless profile-guided optimization is used (Oracle GraalVM).
- **Alternatives** that keep the JIT: AOT caches (Java 24/25) and CRaC.

## Upgrading Java and Spring

Upgrades are routine work: Java 17 → 21 → 25, Spring Boot 2 → 3 (the `javax.*` → `jakarta.*` namespace change) and Boot 3 → 4.

- Automate the mechanical parts with **OpenRewrite** recipes (for example `org.openrewrite.java.migrate.UpgradeToJava25` and `org.openrewrite.java.spring.boot3.UpgradeSpringBoot_3_5`).
- Compile with `--release`.
- Run the full test suite on the new JDK in CI before switching production.
- Read the JDK release notes for removed APIs and changed defaults, such as the security manager being permanently disabled in 24 and stricter warnings about JNI and `sun.misc.Unsafe` use.

## What comes next

Book 26 is complete: you understand Java from the language to the JVM's internals and production operation. Book 27 steps back from any one language to software design: principles, patterns, architecture styles and how to make design decisions that last.

!!! summary "Chapter summary"
    - Spring creates and wires beans (prefer constructor injection), with auto-configuration adding beans conditionally; `--debug` and `/actuator/conditions` explain what was configured.
    - Proxies implement `@Transactional`, `@Cacheable`, `@Async` and security; self-invocation, private/final methods and checked exceptions are the classic failure modes; keep transactions short and free of remote calls.
    - Fix JPA N+1 with fetch joins, entity graphs, batch fetching or DTO projections; make to-one relations lazy, disable open-in-view, batch writes.
    - Size HikariCP pools from database capacity across all pods, with short connection timeouts and leak detection.
    - In containers: heap 60–75% of the limit, at least 2 CPUs or explicit GC and processor count, layered images, startup/readiness/liveness probes, graceful shutdown with preStop.
    - Actuator and Micrometer provide health, metrics and tracing on a private port; native images trade build complexity and closed-world limits for instant startup; automate upgrades with OpenRewrite.

!!! summary "Book 26 summary"
    You can now write modern Java with records, sealed types, pattern matching and virtual threads; explain class files, bytecode, class loading errors, JVM memory areas and object layout; reason about the Java Memory Model and use locks, atomics, concurrent collections, executors and structured concurrency correctly; understand what the HotSpot JIT does, choose and tune garbage collectors from GC logs and diagnose every OutOfMemoryError; profile with JFR and async-profiler and benchmark with JMH; and run Spring Boot services in production with correct transactions, efficient data access, sized connection pools, container settings and observability. Next: **Book 27 — Software Design and Architecture**.

!!! exercise "Exercises"
    1. Demonstrate the self-invocation problem with `@Transactional(propagation = REQUIRES_NEW)` and fix it by moving the method into a separate bean; verify with transaction logging.
    2. Write a test that counts SQL statements for an endpoint, reproduce an N+1 problem, and fix it with an entity graph and with a DTO projection.
    3. Load-test a service with a pool of 10 connections while a transaction contains a 200 ms remote call; observe pending connections, then restructure the code.
    4. Deploy a Spring Boot service to Kubernetes with probes, graceful shutdown and a 1 GiB limit; tune `MaxRAMPercentage` until it survives a load test without OOM kills.
    5. Build the same service as a JAR with an AOT cache and as a native image; compare startup time, RSS and peak throughput.

!!! quiz "Quiz"
    1. A `@Transactional` method called from another method in the same class does not start a transaction. Why?
    2. Why might a HikariCP pool of 100 connections perform worse than 10?
    3. What JVM flags matter when running in a container with a 2 GB memory limit?
    4. Why do Spring Boot apps start slowly, and name two ways to improve it?
    5. What does `spring.jpa.open-in-view=true` do, and why is it often disabled?
