# Vector Search Parameter Cheat Sheet

## 1. Index Parameters at a Glance

### HNSW (pgvector)

```
CREATE INDEX idx ON table USING hnsw (embedding vector_cosine_ops)
  WITH (m = 32, ef_construction = 256);

SET hnsw.ef_search = 100;  -- query time
```

| Parameter | Name | When | What It Controls | Typical Range | Effect of ↑ |
|-----------|------|------|-----------------|---------------|-------------|
| **m** | `m` | BUILD | Max edges per node per layer | 8–64 | ↑ recall ceiling, ↑ index size, ↑ build time |
| **ef_c** | `ef_construction` | BUILD | Search list during construction | 64–512 | ↑ build quality/recall, ↑ build time |
| **ef** | `ef_search` | QUERY | Search list during query | 10–512 | ↑ recall, ↓ QPS, ↑ latency |

**Rule of thumb:** `ef_construction ≥ 2 × m`, `ef_search ≥ K` (number of results requested)

### DiskANN (pg_diskann)

```
CREATE INDEX idx ON table USING diskann (embedding vector_cosine_ops)
  WITH (max_neighbors = 64, l_value_ib = 200);

SET diskann.l_value_is = 100;  -- query time
```

| Parameter | Name | When | What It Controls | Typical Range | Effect of ↑ |
|-----------|------|------|-----------------|---------------|-------------|
| **R** | `max_neighbors` | BUILD | Max edges per node (graph density) | 32–128 | ↑ recall ceiling, ↑ index size, ↑ build time |
| **L_ib** | `l_value_ib` | BUILD | Search list during construction | 100–400 | ↑ build quality/recall, ↑ build time |
| **L_is** | `l_value_is` | QUERY | Search list during query | 10–400 | ↑ recall, ↓ QPS, ↑ latency |

**Rule of thumb:** `l_value_ib ≥ R`, `l_value_is ≥ K`

---

## 2. Parameter Equivalence Map

| Role | HNSW (pgvector) | DiskANN (pg_diskann) | Notes |
|------|----------------|---------------------|-------|
| Graph connectivity | **m** | **R** (`max_neighbors`) | Both control edges/node. R applies to single flat layer; m applies per HNSW layer |
| Build search quality | **ef_c** (`ef_construction`) | **L_ib** (`l_value_ib`) | Larger = better graph but slower build |
| Query search effort | **ef** (`ef_search`) | **L_is** (`l_value_is`) | The main recall↔speed knob at query time |
| Result count | **K** (SQL `LIMIT`) | **K** (SQL `LIMIT`) | Must have ef ≥ K and L_is ≥ K |

**⚠️ ef and L_is are NOT equivalent even at the same numeric value.** At param=100:
- HNSW ef=100 → 253 QPS, 0.992 recall (hierarchical multi-layer search)
- DiskANN L_is=100 → 153 QPS, 0.993 recall (flat single-layer beam search)

HNSW gets ~same recall at 1.65× higher throughput because its layered structure provides free coarse-to-fine filtering.

---

## 3. Build Parameters — Impact on Index

| Parameter | Index Size Impact | Build Time Impact | Recall Ceiling Impact |
|-----------|------------------|-------------------|----------------------|
| HNSW m: 16→32 | +60–80% | +40–60% | +2–5% at high recall |
| HNSW ef_c: 128→256 | None (same index size) | +80–120% | +0.5–1% |
| DiskANN R: 32→64 | +5% (4.0→4.2 GB) | +57% (292→457s) | +0.4% (99.5→99.9%) |
| DiskANN L_ib: 100→200 | None (same index size) | +30–50% | +0.3–0.5% |

### Measured Build Stats (Cohere 1M, 768-dim)

| Index | Config | Build Time | Index Size |
|-------|--------|-----------|------------|
| HNSW | m=32, ef_c=256 | 266s | 3.8 GB |
| DiskANN | R=32, L_ib=200 | 292s | 4.0 GB |
| DiskANN | R=64, L_ib=200 | 457s | 4.2 GB |

---

## 4. Query Parameters — Recall↔QPS↔Latency Tradeoff

### Cheat Table: "I need X recall, what param do I set?"

| Target Recall | HNSW ef_search | QPS | P50 ms | DA-R32 L_is | QPS | P50 ms | DA-R64 L_is | QPS | P50 ms |
|--------------|----------------|-----|--------|-------------|-----|--------|-------------|-----|--------|
| ~0.90 | 10 | 1,104 | 0.88 | 10 | 847 | 1.16 | — | — | — |
| ~0.95 | 20 | 815 | 1.21 | 30 | 568 | 1.74 | 10 | 576 | 1.73 |
| ~0.98 | 40 | 540 | 1.85 | 75 | 331 | 3.04 | 30 | 362 | 2.78 |
| ~0.99 | 100 | 263 | 3.84 | 150 | 193 | 5.23 | 75 | 191 | 5.25 |
| ~0.995 | 128 | 212 | 4.76 | 200 | 147 | 6.88 | 100 | 152 | 6.62 |
| ~0.997 | 200 | 141 | 7.17 | 300 | 96 | 10.54 | 150 | 101 | 9.96 |
| ~0.999 | 512 | 61 | 16.60 | — | — | — | 400 | 33 | 30.63 |

### Cost of Each Extra % of Recall

| Recall Range | HNSW Δ QPS | DA-R64 Δ QPS | Takeaway |
|-------------|-----------|-------------|----------|
| 0.90 → 0.95 | −289 (−26%) | — | Cheap — big recall gain, modest QPS loss |
| 0.95 → 0.99 | −552 (−68%) | −385 (−67%) | Moderate — crossing the knee of the curve |
| 0.99 → 0.995 | −51 (−19%) | −39 (−20%) | Expensive — small recall gain per QPS unit |
| 0.995 → 0.999 | −151 (−71%) | −119 (−78%) | Very expensive — diminishing returns |

**Sweet spot:** 0.99 recall offers the best recall-per-QPS tradeoff for most applications.

---

## 5. Concurrency Parameters

| Parameter | What | Default | Recommended |
|-----------|------|---------|-------------|
| Client connections (C) | Parallel query streams | 1 | Match vCPU count (e.g., C=32 for 32-vCPU VM) |
| `max_connections` | PG max connections | 100 | ≥ C + 20 (overhead) |
| `max_parallel_workers_per_gather` | PG parallelism per query | 2 | 0 (ANN scans are single-threaded) |

### Scaling Behavior (32-vCPU VM)

| Index | C=1 QPS | C=8 | C=16 | C=32 | Scale Factor |
|-------|---------|-----|------|------|-------------|
| HNSW ef=100 | 263 | 1,763 | 3,468 | 6,624 | 25× |
| DA-R32 L=150 | 193 | 1,442 | 2,823 | 4,563 | 24× |
| DA-R64 L=75 | 191 | 1,483 | 2,928 | 4,631 | 24× |

Both scale ~24–26× (near-linear). The HNSW/DiskANN ratio stays constant under concurrency.

---

## 6. PostgreSQL Tuning Parameters (for vector workloads)

| Parameter | Default | Recommended | Why |
|-----------|---------|-------------|-----|
| `shared_buffers` | 128 MB | **25% of RAM** (32 GB for 128 GB VM) | Keep entire index in buffer pool |
| `effective_cache_size` | 4 GB | **75% of RAM** (96 GB) | Planner: prefer index scan |
| `work_mem` | 4 MB | **1 GB** | Sort/hash in memory |
| `maintenance_work_mem` | 64 MB | **8 GB** | Faster index builds |
| `huge_pages` | try | **on** | Reduce TLB misses for large shared_buffers |
| `random_page_cost` | 4.0 | **1.1** | Everything in RAM, no seek penalty |
| `effective_io_concurrency` | 1 | **200** | Prefetch hint |
| `max_parallel_workers_per_gather` | 2 | **0** | ANN is single-scan; parallelism adds overhead |
| `wal_level` | replica | **minimal** | Reduces WAL volume during bulk load |
| `max_wal_senders` | 10 | **0** (if no replication) | Required for wal_level=minimal |
| `full_page_writes` | on | **off** (bench only) | Reduces WAL I/O |
| `synchronous_commit` | on | **off** (bench only) | Reduces WAL sync |
| `checkpoint_completion_target` | 0.9 | **0.9** | Spread checkpoint I/O |
| `checkpoint_timeout` | 5min | **30min** | Less frequent checkpoints |
| `max_wal_size` | 1 GB | **16 GB** | Fewer forced checkpoints |

**⚠️ wal_level=minimal, full_page_writes=off, synchronous_commit=off are for benchmarking only — not for production.**

---

## 7. Distance Metrics

| Metric | pgvector Operator | pgvector Ops Class | pg_diskann Ops Class |
|--------|------------------|--------------------|---------------------|
| L2 (Euclidean) | `<->` | `vector_l2_ops` | `vector_l2_ops` |
| Cosine | `<=>` | `vector_cosine_ops` | `vector_cosine_ops` |
| Inner Product | `<#>` | `vector_ip_ops` | `vector_ip_ops` |

**Our benchmarks use cosine distance** (`vector_cosine_ops`). When using cosine, vectors are normalized internally — the distance function computes `1 - dot(a,b)`.

---

## 8. Quick Decision Matrix

| If you need... | Use | Config |
|---------------|-----|--------|
| Max QPS at ≥0.95 recall | **HNSW** | m=32, ef_c=256, ef=20 → 815 QPS |
| Max QPS at ≥0.99 recall | **HNSW** | m=32, ef_c=256, ef=100 → 263 QPS |
| Max recall (≥0.999) | **DA-R64** | R=64, L_ib=200, L_is=400 → 0.999 recall |
| Fastest build | **HNSW** | m=32, ef_c=256 → 266s |
| Smallest index | **HNSW** | m=32 → 3.8 GB |
| Best concurrent throughput | **HNSW** | ef=100, C=32 → 6,624 QPS |
| Index >> RAM (future) | **DiskANN** | Designed for SSD-resident graphs |

---

## 9. Common Gotchas

| Gotcha | Symptom | Fix |
|--------|---------|-----|
| ef_search < K | Recall drops below expected | Set `ef_search ≥ K` always |
| l_value_is < K | Same as above for DiskANN | Set `l_value_is ≥ K` |
| Wrong index selected | EXPLAIN shows seq scan or wrong index | `SET enable_seqscan = off;` or check `amcostestimate` |
| Multiple DiskANN indexes | Planner picks wrong one (known bug) | Drop competing indexes or use `SET` hints |
| shared_buffers too small | High buffer read (disk) in EXPLAIN | Set shared_buffers ≥ index size |
| Comparing ef=X vs L_is=X directly | Unfair comparison (different algorithms) | Always compare at **matched recall**, not matched params |
| huge_pages=on but not allocated | PG fails to start | `sysctl vm.nr_hugepages=N` where N ≥ shared_buffers/2MB |
| DiskANN build with L_ib < R | Poor graph quality | Always set `l_value_ib ≥ max_neighbors` |

---

## 10. SQL Quick Reference

```sql
-- Create HNSW index
CREATE INDEX idx_hnsw ON items
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 32, ef_construction = 256);

-- Create DiskANN index
CREATE INDEX idx_diskann ON items
  USING diskann (embedding vector_cosine_ops)
  WITH (max_neighbors = 64, l_value_ib = 200);

-- Set search params
SET hnsw.ef_search = 100;
SET diskann.l_value_is = 100;

-- Run ANN query (K=10)
SELECT id, embedding <=> '[0.1, 0.2, ...]'::vector AS dist
FROM items
ORDER BY embedding <=> '[0.1, 0.2, ...]'::vector
LIMIT 10;

-- Check which index is used
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM items
ORDER BY embedding <=> '[0.1, 0.2, ...]'::vector
LIMIT 10;

-- Monitor buffer usage
SELECT * FROM pg_stat_user_indexes WHERE indexrelname LIKE 'idx_%';
```