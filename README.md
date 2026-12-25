<div align="center">

# TypeAheadX

### Low-latency search autocomplete with distributed caching and fault tolerance

A search suggestion engine built with sharded Redis, PostgreSQL,
consistent hashing, request coalescing, and time-decayed ranking.

[![CI](https://github.com/Ujjwaljain16/TypeAheadX/actions/workflows/ci.yml/badge.svg)](https://github.com/Ujjwaljain16/TypeAheadX/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Redis](https://img.shields.io/badge/Redis-DC382D?logo=redis&logoColor=white)](https://redis.io/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Demo](#demo) · [Quickstart](#quickstart) · [Architecture](#architecture) · [Benchmarks](#benchmarks) · [Fault Tolerance](#fault-tolerance) · [Documentation](#documentation)

</div>

---

## Overview

A user types `macbook` into a search bar. Before they finish typing,
the application may have already made seven autocomplete requests.

Multiply that by thousands of users, concentrate traffic around popular
prefixes, and continuously update rankings as people select suggestions.

TypeAheadX explores how to serve this workload efficiently while
handling cache failures, concurrent updates, and database slowdowns.

The engine returns the top 10 suggestions from a corpus of 150,000
real search queries, combining historical popularity with recent
search activity.

## Engineering highlights

| Metric | Measured result |
|---|---|
| Median cache-hit latency | **1.16 ms** at 300 requests/s |
| Single-worker throughput | **900 requests/s** with zero errors on a Linux CI runner |
| Tail latency | **6.7 ms p99** at 900 requests/s on the same runner |
| Cache stampede prevention | **200 concurrent identical misses → 1 database query** in a single-worker experiment |
| Redis node failure | **0% HTTP errors** during the failure experiment |
| Concurrent write correctness | **0% lost updates**, down from 67–70% |
| Batch write latency | **~14 ms**, down from ~500 ms for 100 queries |
| API CPU utilization | **74% → 36%** at 500 requests/s |

Results were measured using controlled workloads on a development
laptop and a shared Linux CI runner. See [Benchmarks](#benchmarks)
for the methodology and environment-specific results.

## Demo

### Autocomplete during a Redis node failure

![TypeAheadX continuing to serve suggestions while a Redis node is terminated](./docs/assets/demo-redis-node-killed.webp)

A Redis node is terminated while the application continues receiving
autocomplete requests.

The affected node's circuit breaker opens, requests for its keys
fall back to PostgreSQL, and the remaining cache nodes continue
serving traffic.

**Observed outcome — zero HTTP errors during the demonstration.**

[Demo capture script](./benchmarks/demo/capture_demo.py) ·
[Failure analysis](./docs/postmortems.md)

<details>
<summary><strong>View the autocomplete interface</strong></summary>

![TypeAheadX autocomplete suggestions](./docs/assets/ui-suggestions.png)

The Next.js frontend supports debounced requests, cancellation of
outdated searches, and keyboard navigation.

</details>

## Quickstart

### Prerequisites

- Python 3.11
- Node.js 22
- Docker with Docker Compose

### 1. Clone the repository

```bash
git clone https://github.com/Ujjwaljain16/TypeAheadX.git
cd TypeAheadX
```

### 2. Start PostgreSQL and Redis

```bash
docker compose up -d
```

The local infrastructure includes four database containers.

| Service | Host port |
|---|---:|
| PostgreSQL | 5433 |
| Redis Node A | 6379 |
| Redis Node B | 6380 |
| Redis Node C | 6381 |

### 3. Configure the backend

```bash
cd backend

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

On Windows, activate the virtual environment using:

```powershell
.venv\Scripts\Activate.ps1
```

### 4. Load the dataset

```bash
python ingest.py
```

The ingestion script creates the database schema and loads 150,000
search queries from the processed dataset.

### 5. Start the API

```bash
uvicorn app.main:app --port 8000
```

### 6. Start the frontend

In a separate terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

| Service | URL |
|---|---|
| Search interface | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| Interactive API documentation | http://localhost:8000/docs |

### 7. Try a search

```bash
curl "http://localhost:8000/suggest?q=iph"
```

To stop the database containers, run the following from the
repository root:

```bash
docker compose down
```

[Backend configuration](./backend/README.md) ·
[Dataset documentation](./data/README.md)

## Architecture

![TypeAheadX architecture and failure boundaries](./docs/assets/architecture.svg)

The system separates latency-sensitive suggestion requests from
popularity updates.

| Component | Responsibility |
|---|---|
| Next.js | Search interface and request management |
| FastAPI | Request validation, normalization, and orchestration |
| Consistent hash ring | Assign prefix keys to Redis nodes |
| Redis | Cache frequently requested suggestions |
| PostgreSQL | Store search queries and popularity counters |
| Write buffer | Aggregate selection events |
| Database guard | Limit the impact of stalled database reads |
| Circuit breakers | Isolate unavailable dependencies |

[Detailed architecture](./docs/ARCHITECTURE.md)

## How it works

### Read path

```mermaid
flowchart TD
    A[GET /suggest] --> B[Normalize Prefix]
    B --> C[Consistent Hash Ring]

    C --> D[Redis Node A]
    C --> E[Redis Node B]
    C --> F[Redis Node C]

    D --> G{Cache Hit?}
    E --> G
    F --> G

    G -->|Yes| H[Return Suggestions]
    G -->|No or Unavailable| I[Request Coalescing]

    I --> J[Database Guard]
    J --> K[(PostgreSQL)]
    K --> L[Rank Matching Queries]
    L --> M[Cache Top 10 Results]
    M --> H
```

1. Normalize case, whitespace, and Unicode input.
2. Determine the Redis node responsible for the prefix.
3. Return the cached suggestions when available.
4. Coalesce concurrent requests for the same missing prefix.
5. Execute an indexed PostgreSQL prefix query.
6. Rank matching candidates and cache the top 10 results.

Empty result sets are cached as well, avoiding repeated database
queries for nonexistent prefixes.

### Write path

```mermaid
flowchart LR
    A[POST /search] --> B[In-Memory Counter]
    B --> C[Bounded Write Buffer]
    C --> D[Batch Flush]
    D --> E[Atomic SQL Upsert]
    E --> F[(PostgreSQL)]
    E --> G[Invalidate Cached Prefixes]
```

When a user selects a suggestion, the API increments an in-memory
counter and acknowledges the request.

A background worker aggregates updates and flushes them to PostgreSQL
using a single atomic SQL statement.

| Configuration | Value |
|---|---:|
| Flush interval | 10 seconds |
| Distinct-query flush threshold | 100 |
| Maximum buffered distinct queries | 50,000 |
| Cache TTL | 300 seconds |

Aggregating writes reduces database round trips during traffic spikes.
After a successful flush, affected prefix entries are invalidated.

The buffer is intentionally in memory. An API process crash can lose
approximately one normal flush window of unpersisted popularity updates.

[Write path design](./docs/write-path-design.md)

## Distributed caching

### Consistent hashing

TypeAheadX distributes prefix keys across three independent Redis
nodes using a consistent hash ring with 500 virtual nodes.

Each normalized prefix maps to a cache owner.

```mermaid
flowchart TD
    A[Prefix Key] --> B[Hash Function]
    B --> C[Consistent Hash Ring]

    C --> D[Redis A]
    C --> E[Redis B]
    C --> F[Redis C]
```

Consistent hashing limits key redistribution when the cache topology
changes.

| Partitioning strategy | Keys remapped when adding a fourth node |
|---|---:|
| Modulo hashing | ~75% |
| **Consistent hashing** | **~26%** |

Measured key ownership remained within 1.8 percentage points of an
even three-way split.

**Trade-off:** evenly distributed keys do not guarantee evenly
distributed traffic. A disproportionately popular prefix can still
overload its owning node.

[Consistent hashing analysis](./docs/consistent-hashing-design.md)

### Cache-aside strategy

Each prefix is stored as a separate JSON document.

```text
suggestion:i
suggestion:ip
suggestion:iph
suggestion:ipho
suggestion:iphon
suggestion:iphone
```

A cache hit returns the stored suggestions directly. A miss triggers
a database lookup followed by cache population.

Cache entries expire after 300 seconds. Successful popularity updates
also invalidate affected prefix entries.

A concurrent invalidation and cache-fill race can leave stale results
until the TTL expires.

[Cache design](./docs/cache-design.md)

### Cache stampede prevention

Popular prefixes can generate many simultaneous database queries
when their cached results expire.

TypeAheadX implements per-process single-flight request coalescing.

```mermaid
flowchart LR
    A[Request 1] --> E[Single-Flight]
    B[Request 2] --> E
    C[Request 3] --> E
    D[Request 200] --> E

    E --> F[One Database Query]
    F --> G[Shared Result]
    G --> H[Waiting Requests]
```

| Experiment | Database queries |
|---|---:|
| 200 simultaneous identical misses — original | 3.5–10 on average across runs |
| 200 simultaneous identical misses — optimized | **1** |

The coalescing mechanism operates within each API process.
Multiple workers maintain independent in-flight requests.

## Ranking algorithm

Search suggestions combine long-term popularity with recent activity.

```math
Score(q,t) = H_q + \beta R_q e^{-\lambda \Delta t}
```

| Variable | Meaning |
|---|---|
| `H` | Historical popularity count |
| `R` | Recent activity count |
| `β` | Relative weight of recent activity |
| `λ` | Decay rate |
| `Δt` | Elapsed time in hours |

A frequently selected query receives a temporary ranking boost.
As activity subsides, the recent contribution decays toward zero.

Computing the decay at read time allows trending queries to fade
without a scheduled background job updating every stored score.

The measured additional query cost was approximately 0.8 ms in the
worst tested case.

[Ranking design decision](./docs/adrs/005-read-time-trending-ranking.md)

## Database design

PostgreSQL acts as the persistent source of truth for query data
and popularity counters.

Prefix searches use a B-tree index with the `text_pattern_ops`
operator class to support indexed prefix matching.

Conceptually, a suggestion query follows this pattern:

```sql
SELECT query
FROM queries
WHERE query LIKE 'iph%'
ORDER BY score DESC
LIMIT 10;
```

This is illustrative SQL. The implementation calculates the decayed
ranking expression during retrieval.

### Why PostgreSQL?

The current dataset and workload benefit from:

- Transactional popularity updates.
- Indexed prefix searching.
- Atomic batch upserts.
- Persistent storage without an additional search service.

Measured prefix query execution ranged from approximately
**0.04 ms to 3.6 ms** across the 150,000-row corpus.

Short prefixes remain the most expensive searches because they
match more candidates before ranking. These prefixes also receive
the greatest benefit from caching.

[Storage engine decision](./docs/adrs/001-storage-engine.md)

## Benchmarks

Performance was evaluated using a custom open-loop load generator,
seeded query workloads, and interleaved comparisons between the
original and optimized implementations.

Latency is measured from the intended request send time to account
for coordinated omission.

### Application performance

**Environment:** one Uvicorn worker on a 16-thread Windows laptop,
with PostgreSQL and Redis running in Docker.

| Metric | Original | Optimized |
|---|---:|---:|
| Cache-hit p50 at 300 requests/s | 1.87 ms | **1.16 ms** |
| API CPU at 500 requests/s | 74% | **36%** |
| Throughput before saturation | ~600–650 rps | **~700–800 rps** |
| 5× traffic burst p50 | 710 ms | **2.2 ms** |
| 5× traffic burst errors | 1.5% | **0%** |
| Batch flush of 100 queries | ~500 ms | **~14 ms** |
| Lost updates with six concurrent flushers | 67–70% | **0%** |

### Optimization impact

| Optimization | Improvement |
|---|---:|
| Median cache-hit latency | ~38% lower |
| API CPU utilization | ~51% lower |
| Batch flush latency | ~97% lower |
| Concurrent update loss | Eliminated in the tested workload |

### Linux benchmark

The implementation was also evaluated on a shared four-vCPU
GitHub-hosted Linux runner.

The application, Redis, PostgreSQL, and load generator shared the
same machine.

| Workload | Original | Optimized |
|---|---|---|
| 200 rps, 1 worker | 2.5 ms p50, 46% CPU | **1.3 ms p50, 19% CPU** |
| 500 rps, 1 worker | Saturated with high error rate | **500 successful rps, 1.1 ms p50** |
| 900 rps, 1 worker | 0 successful rps | **900 successful rps, 6.7 ms p99** |
| 1,500 rps, 2 workers | 0 successful rps | **1,500 successful rps, zero errors** |
| 200 simultaneous misses across 20 keys | ~17–20 DB transactions per key | **~2 per key** |

The Linux runner is shared infrastructure, so results vary between
runs. The interleaved comparisons provide stronger evidence than
individual throughput measurements.

### Benchmark limitations

- Traffic uses real query strings and popularity distributions with
  simulated typing behavior.
- Measurements use loopback networking.
- The load generator and application share a machine.
- Performance at million-row scale has not been measured.
- Long-duration soak testing remains outstanding.
- Reported throughput represents tested workloads, not a production
  capacity guarantee.

[Benchmark methodology](./docs/benchmarks.md) ·
[Benchmark suite](./benchmarks/README.md) ·
[Raw measurements](./benchmarks/results/) ·
[GitHub Actions benchmark](./.github/workflows/benchmark.yml)

## Fault tolerance

TypeAheadX isolates dependency failures so that unaffected requests
can continue processing.

![Autocomplete operating with an unavailable Redis node](./docs/assets/ui-redis-down.png)

### Redis node failure

Each Redis node maintains its own circuit breaker.

When a node becomes unavailable:

1. A failed cache operation triggers the breaker.
2. Subsequent requests skip the unavailable node.
3. Requests for affected prefixes fall back to PostgreSQL.
4. Other cache nodes continue serving requests.
5. The unavailable node is retried during recovery.

Automatic Redis client retries are disabled to prevent hidden retry
delays from extending request latency.

| Experiment at 100 requests/s | Original | Optimized |
|---|---:|---:|
| Redis node stopped or frozen | 36–38% errors | **0% errors** |
| Observed p99 during optimized failure run | — | **~9 ms** |

[Cache failure handling](./docs/adrs/004-cache-failure-handling.md)

### Database failure

A stalled database can exhaust application request threads if every
cache miss waits indefinitely.

TypeAheadX protects database reads using:

- A two-second request deadline.
- A bulkhead limiting concurrent database work.
- A circuit breaker for repeated dependency failures.
- Explicit `503 Service Unavailable` responses with `Retry-After`.

Cached suggestions remain available while database-dependent
requests fail within the configured deadline.

| PostgreSQL frozen for 20 seconds | Original | Optimized |
|---|---:|---:|
| Time with zero successful requests | 14 s | **0 s** |
| Observed stalled request duration | ~6 s | **≤2 s for failed reads** |
| Cached prefixes | Disrupted | Remained available |

Writes follow a separate failure strategy because an interrupted
database write may still complete after the client times out.
An unsafe retry could duplicate popularity increments.

[Database deadlines and durability](./docs/adrs/006-write-path-durability-and-db-deadlines.md)

### Failure handling matrix

| Failure | System response |
|---|---|
| Redis node unavailable | Bypass the affected node and query PostgreSQL |
| Redis node unavailable at startup | Retry when the node becomes available |
| Database read stalls | Enforce deadline and return an explicit failure |
| Transient batch flush failure | Requeue affected events |
| Invalid row in a batch | Isolate the invalid row and persist valid updates |
| Write buffer reaches capacity | Apply backpressure through `503` and `Retry-After` |
| API process terminates | Unflushed in-memory increments may be lost |

## Observability

The API exposes operational counters and diagnostic endpoints for
investigating cache behavior, database failures, and write buffering.

| Endpoint | Purpose |
|---|---|
| `GET /metrics` | Application and dependency counters |
| `GET /ready` | Readiness: `ready`, `degraded` (database down, cache still answers) or 503 |
| `GET /cache/debug?prefix=iph` | Inspect cache key ownership |
| `GET /cache/metrics` | Cache metrics |
| `GET /write/metrics` | Write aggregation and flush statistics |

| Application metrics | Cache ownership |
|---|---|
| ![Application metrics](./docs/assets/metrics.png) | ![Cache diagnostics](./docs/assets/cache-debug.png) |

Debug and metrics endpoints are intended for development environments.

```dotenv
ENABLE_DEBUG_ENDPOINTS=false
```

[Configuration reference](./backend/README.md)

## API reference

### Retrieve suggestions

```http
GET /suggest?q=iph
```

```bash
curl "http://localhost:8000/suggest?q=iph"
```

Returns up to ten ranked suggestions matching the normalized prefix.

### Record a selection

```http
POST /search
Content-Type: application/json
```

```json
{
  "query": "iphone"
}
```

```bash
curl -X POST "http://localhost:8000/search" \
  -H "Content-Type: application/json" \
  -d '{"query":"iphone"}'
```

The selection is accepted into the write buffer and contributes to
popularity ranking after persistence and cache invalidation.

### Inspect cache ownership

```bash
curl "http://localhost:8000/cache/debug?prefix=iph"
```

The interactive FastAPI documentation is available at
[localhost:8000/docs](http://localhost:8000/docs) when running locally.

## Engineering postmortems

Several experiments exposed defects in the original implementation.

| Problem | Root cause | Resolution |
|---|---|---|
| Stale suggestions | Cache reads and invalidations used different keys | Consistent cache key construction |
| Redis failure caused an API outage | Dependency failures propagated through the request path | Per-node circuit breakers and database fallback |
| A 250 ms timeout became several seconds | Hidden Redis client retries and backoff | Explicit retry configuration |
| Concurrent writers lost 67–70% of updates | Application-level read-modify-write race | Atomic PostgreSQL upserts |
| Frozen PostgreSQL exhausted request threads | Blocking database calls lacked an effective deadline | Read deadlines, bulkheads, and circuit breakers |
| Misleading benchmark results | Closed-loop load generation and timing drift | Open-loop workloads and interleaved comparisons |

Each postmortem documents the observed symptom, root cause,
investigation, fix, and remaining trade-offs.

[Read the postmortems](./docs/postmortems.md) ·
[Engineering lessons](./docs/lessons-learned.md)

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Frontend | Next.js 16, React 19 |
| Database | PostgreSQL 15 |
| Distributed cache | Redis 7, three independent nodes |
| Partitioning | Consistent hashing with virtual nodes |
| Ranking | Historical popularity and exponential decay |
| Concurrency | Request coalescing, atomic SQL upserts |
| Resilience | Circuit breakers, bulkheads, deadlines, backpressure |
| Testing | pytest, property-based testing, Vitest |
| Infrastructure | Docker Compose, GitHub Actions |

## Testing

The repository includes unit tests, integration tests against real
database services, property-based tests, and fault-injection experiments.

| Test category | Count |
|---|---:|
| Backend tests | 181 |
| Backend tests without external services | 107 |
| PostgreSQL and Redis integration tests | 74 |
| Frontend tests | 16 |
| Mutation checks | 17/17 |

### Backend

```bash
cd backend

pip install -r requirements-dev.txt
pytest
```

Integration tests require dedicated PostgreSQL and Redis instances
configured through:

```text
TAX_TEST_PG_DSN
TAX_TEST_REDIS_NODES
```

> [!WARNING]
> Integration tests flush the configured Redis instances. Use disposable
> test services and a dedicated test database.

[Integration test configuration](./backend/tests/conftest.py)

### Frontend

```bash
cd frontend

npm ci
npm run lint
npm test
npm run build
```

### Performance and failure testing

The benchmark suite includes:

- Open-loop load generation.
- Cache-hit and cache-miss workloads.
- Concurrent request bursts.
- Redis node termination and freeze experiments.
- PostgreSQL stall experiments.
- Concurrent write correctness checks.
- Consistent hashing simulations.
- Interleaved original-vs-optimized comparisons.

[Run the benchmarks](./benchmarks/README.md)

## Repository structure

```text
TypeAheadX/
├── backend/
│   ├── app/
│   │   ├── api/             HTTP endpoints
│   │   ├── services/        Normalization and suggestion logic
│   │   ├── cache/           Hash ring and Redis nodes
│   │   ├── write_buffer/    Aggregation and batch persistence
│   │   ├── database/        Database configuration and guards
│   │   └── repositories/    Data access
│   ├── tests/               Unit and integration tests
│   └── ingest.py            Dataset ingestion
├── frontend/                Next.js search interface
├── benchmarks/              Load tests and failure experiments
│   ├── results/             Recorded measurements
│   ├── simulations/         Design simulations
│   └── demo/                Demo capture tooling
├── data/                    Search query corpus
├── docs/                    Architecture, ADRs and postmortems
└── .github/                 CI and benchmark workflows
```

## Documentation

| Resource | Description |
|---|---|
| [Architecture](./docs/ARCHITECTURE.md) | System components and request lifecycle |
| [Cache design](./docs/cache-design.md) | Cache strategy and invalidation |
| [Consistent hashing](./docs/consistent-hashing-design.md) | Partitioning and key redistribution |
| [Write path](./docs/write-path-design.md) | Buffering, batching, and persistence |
| [Architecture decisions](./docs/adrs/) | Design alternatives and trade-offs |
| [Benchmarks](./docs/benchmarks.md) | Methodology and measured results |
| [Benchmark guide](./benchmarks/README.md) | Reproducing experiments |
| [Postmortems](./docs/postmortems.md) | Failures and root-cause analysis |
| [Lessons learned](./docs/lessons-learned.md) | Engineering insights |
| [Dataset](./data/README.md) | Corpus source and preprocessing |

## Limitations and roadmap

The current implementation is designed for reproducible system design
experiments and local development. It has not been validated against
production traffic.

### Completed

- [x] Indexed prefix search over 150,000 queries
- [x] Distributed Redis caching
- [x] Consistent hashing with virtual nodes
- [x] Request coalescing
- [x] Atomic batch popularity updates
- [x] Time-decayed trending ranking
- [x] Dependency failure isolation
- [x] Reproducible performance benchmarks

### Planned

- [x] Rate limiting for popularity updates
- [ ] Authentication for popularity updates
- [ ] Ranking parameter evaluation using real traffic
- [ ] Million-row dataset benchmarks
- [ ] Long-duration soak testing
- [ ] Dedicated load generator infrastructure
- [ ] Precomputed top-K results for high-volume short prefixes
- [ ] Idempotent write operations
- [ ] Durable write buffering

The current `/search` endpoint accepts unauthenticated updates.
Avoid exposing it publicly without appropriate access controls.

## Contributing

Contributions are welcome, especially around caching strategies,
ranking algorithms, reproducible benchmarks, and failure testing.

For performance-related changes, include the workload configuration,
environment, and before-and-after measurements where possible.

## License

The source code is distributed under the [MIT License](./LICENSE).

The search query corpus is derived from the public AmazonQAC dataset
and remains subject to its own terms.

[Dataset attribution](./data/README.md)

---

<div align="center">

Built by [Ujjwal Jain](https://github.com/Ujjwaljain16)

</div>
