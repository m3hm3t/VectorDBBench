# pg_diskann vs pgvector (HNSW) — Performance Summary

**Consolidated findings from benchmark sweeps and Linux perf profiling**

Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10) | VM: Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM) | PostgreSQL 17.7 — pgvector 0.8.1, pg_diskann 0.6.3

---

## Executive Summary

On the Cohere-Medium-1M dataset (1M vectors, 768 dimensions), HNSW (pgvector) delivers 263 QPS at 0.99 recall vs DiskANN (pg_diskann) at 193 QPS — a **1.36× gap**. The gap widens at higher recall: 1.47× at 0.997, 1.85× at 0.999. The P50 latency gap at ~0.99 recall is 1.39ms (5.23ms vs 3.84ms).

**Profiling methodology:** We ran three rounds of Linux `perf` profiling (cpu-clock sampling, page-fault tracing, differential flamegraphs, and `pg_stat_activity` wait-event sampling) on the same VM and dataset. Each round isolated specific questions — buffer distribution, page fault sources, and extension-level CPU decomposition. All profiling used single-client serial queries to get clean per-query attribution.

**Three profiling-confirmed root causes:**
1. **Per-buffer FFI overhead:** DiskANN processes 630 bufs/ms vs HNSW's 984 bufs/ms (56% gap), measured via EXPLAIN BUFFERS + latency. Buffer count ratio is 1.0–1.4× across recall bands. The per-buffer cost difference accounts for the larger share of the total gap.
2. **Per-query heap allocation:** DiskANN's priority queue and visited set grow dynamically each query, causing 130K–162K page faults per 30s (vs ~10 for HNSW).
3. **Extension lifecycle overhead:** Per-scan Tokio runtime, per-query telemetry, and unbatched buffer pin/unpin add ~12K FFI boundary crossings per query.

65–75% of DiskANN's CPU samples are in extension-controlled code paths (buffer prefetch, read, release, FFI wrappers). 12 optimizations have been identified and prioritized (P0–P2). The P0 items (pre-allocation, prefetch reduction, buffer batching) target code paths accounting for 70%+ of the measured overhead.

---

## 1. Headline Results

Benchmark run on PostgreSQL 17.7 (compiled with -O2 optimization), on a dedicated Azure VM (Standard_D32s_v6, 32 vCPU, 128 GB RAM). PostgreSQL tuned with shared_buffers=32GB, huge_pages=on, jit=off. The entire dataset fits in shared_buffers — all queries are served from memory with zero disk I/O.

### QPS at Matched Recall (~0.99)

| Index | Search Param | QPS | Recall | P50 (ms) | P99 (ms) | vs HNSW |
|-------|-------------|-----|--------|----------|----------|---------|
| HNSW m=32 | ef=100 | **263** | 0.9915 | 3.84 | 5.36 | — |
| DiskANN R=32 | L=150 | 193 | 0.9891 | 5.23 | 6.60 | 1.36× slower |
| DiskANN R=64 | L=75 | 191 | 0.9921 | 5.25 | 7.10 | 1.38× slower |

The HNSW-to-DiskANN gap is 1.36–1.38× at ~0.99 recall. This gap widens at higher recall:

| Recall Target | HNSW QPS | DA-R32 QPS | DA-R64 QPS | Gap (HNSW/DA-R32) |
|--------------|----------|-----------|-----------|-------------------|
| ~0.98 | 540 (ef=40, R=.976) | 331 (L=75, R=.978) | 362 (L=30, R=.981) | 1.63× |
| ~0.99 | 263 (ef=100, R=.992) | 193 (L=150, R=.989) | 191 (L=75, R=.992) | 1.36× |
| ~0.997 | 141 (ef=200, R=.997) | 96 (L=300, R=.995) | 101 (L=150, R=.997) | 1.47× |
| ~0.998 | 77 (ef=400, R=.999) | 69 (L=400, R=.995)† | 46 (L=300, R=.998) | 1.12–1.67× |
| ~0.999 | 61 (ef=512, R=.999) | — | 33 (L=400, R=.999) | 1.85× |

† DA-R32 reaches a maximum of 0.9954 recall at L=400. It cannot reach the 0.998+ band.

---

## 2. QPS vs Recall Tradeoff

The recall-QPS curve shows the fundamental tradeoff. An independent team also ran a separate benchmark (on a smaller 8-core, 64G RAM machine with the same dataset and extensions) and observed the same pattern: HNSW above DiskANN at every recall level, with the gap widening at high recall.

![Recall vs QPS](results_round3_vm3/plots/01_recall_vs_qps.png)

- HNSW QPS > DiskANN QPS at every measured recall level (0.89–0.999), in both our test and the independent run.
- The HNSW/DiskANN QPS ratio increases with recall: 1.36× at 0.99, 1.47× at 0.997, 1.85× at 0.999.
- DiskANN throughput range: 847 QPS (L=10, recall 0.89) → 193 QPS (L=150, recall 0.99) → 69 QPS (L=400, recall 0.995). HNSW throughput range: 1,104 QPS (ef=10, recall 0.89) → 263 QPS (ef=100, recall 0.99) → 77 QPS (ef=400, recall 0.999).
- At 0.999 recall: HNSW 61 QPS (ef=512) vs DiskANN R64 33 QPS (L=400) — 1.85× ratio.

![P50 Latency vs Recall](results_round3_vm3/plots/04_recall_vs_p50.png)

---

## 2b. Effect of Higher Build Quality (L_ib=400)

We tested whether spending more time during index construction improves search performance. The `l_value_ib` (L_ib) parameter controls the search list size used during Vamana graph construction — higher values explore more candidates when selecting graph edges, producing a denser, potentially higher-quality graph. All other benchmarks in this report use L_ib=200 (the default). Here we test L_ib=400.

| Index | L_ib | Build Time | Δ Build | QPS at ~0.99 R | Recall | vs L_ib=200 |
|-------|------|-----------|---------|---------------|--------|-------------|
| DA-R32 | 200 | 292s | — | 193 | 0.9891 | — |
| DA-R32 | **400** | 516s | **+77%** | 189 | 0.9911 | **-2% QPS, +0.002 recall** |
| DA-R64 | 200 | 451s | — | 191 | 0.9921 | — |
| DA-R64 | **400** | 850s | **+89%** | 177 | 0.9937 | **-7% QPS, +0.002 recall** |

**Observations:**
- Recall change: +0.001–0.007 across all search_list values (less than +0.3% absolute).
- QPS change: R=32 loses 1–5%, R=64 loses 5–10%. Higher L_ib produces more edges to evaluate per hop, increasing buffer reads.
- Build time: +77% (R=32) and +89% (R=64). Index sizes unchanged (determined by R, not L_ib).
- HNSW/DiskANN gap: At ~0.99 recall, HNSW (263 QPS) vs DA-R32/L_ib=400 (189 QPS) = 1.39×, unchanged from L_ib=200.

---

## 3. Concurrent Scaling

Under concurrent load, the HNSW-DiskANN gap persists at the same ratio — the bottleneck is per-query, not contention-related:

| Index | Param | C=1 QPS | C=8 QPS | C=16 QPS | C=32 QPS | Scale |
|-------|-------|---------|---------|----------|----------|-------|
| HNSW m32 | ef=100 | 253 | 1,763 | 3,468 | 6,624 | 26× |
| DA-R32 | L=150 | 190 | 1,442 | 2,823 | 4,563 | 24× |
| DA-R64 | L=75 | 195 | 1,483 | 2,928 | 4,631 | 24× |

![Concurrent QPS](results_round3_vm3/plots/09_concurrent_qps.png)

![Concurrent Scaling](results_round3_vm3/plots/10_concurrent_scaling.png)

- At C=32: HNSW 6,624 QPS (ef=100) vs DiskANN R32 4,563 QPS (L=150) — 1.45× ratio, consistent with the 1.36× ratio at C=1.
- Scale factors: HNSW 26× (C=1→C=32), DiskANN R32 24× (C=1→C=32), DiskANN R64 24× (C=1→C=32).
- The HNSW/DiskANN ratio does not increase under concurrency, indicating the overhead is per-query, not caused by shared resource contention.

---

## 4. Latency Percentile Analysis

![Combined Latency](results_round3_vm3/plots/08_combined_latency.png)

![Recall vs P99](results_round3_vm3/plots/06_recall_vs_p99.png)

---

## 5. Extension-Level Overhead Comparison

pgvector and pg_diskann are both PostgreSQL extensions that call the same buffer manager, yet pg_diskann pays a measurably higher per-operation cost. This table breaks down where pg_diskann loses and wins relative to pgvector:

| Category | pgvector (HNSW) | pg_diskann (DiskANN) | Root Cause |
|----------|----------------|---------------------|-----------|
| Per-buffer CPU cost | ~1.02 µs | ~1.59 µs (+56%) | Rust→C FFI wrapper per call |
| Data structure alloc | Once per query (PG palloc) | Grow dynamically per query (Rust realloc) | Different allocator model |
| Page faults | ~10 total / 30s | ~130K–162K / 30s | Rust heap alloc/dealloc cycle |
| Distance computation | 24% CPU (scalar/SSE) | 18.6% CPU (AVX-512) | **pg_diskann is better here** |
| TOAST handling | 11.1% CPU (decompression) | 0% (inline vectors) | **pg_diskann is better here** |
| Visited set | 3.3% CPU (C tidhash) | 4.5% CPU (Rust HashMap + SipHash) | Crypto-grade hash overhead |
| Priority queue | Built into HNSW traversal | 6.3% CPU (separate sorted array) | Algorithm difference |

pgvector: 99.5% of CPU samples are in PostgreSQL core functions (0% attributable to extension-specific code). pg_diskann: 15–20% of CPU samples are attributable to extension-level overhead (FFI wrappers, Rust allocator, per-buffer cost premium). pg_diskann has lower distance computation cost (18.6% vs 24% — AVX-512 vs scalar/SSE) and zero TOAST decompression cost (11.1% in pgvector). The net overhead comes from the buffer access path.

---

## 6. Profiling Root Causes — Why DiskANN Is Slower

Using Linux `perf` (cpu-clock sampling at 999 Hz, page-fault tracing, differential flamegraphs, and `pg_stat_activity` wait-event polling at 5ms intervals), we identified three root causes for the performance gap. The workload is **100% CPU-bound** — zero I/O waits, zero lock waits. All data fits in shared_buffers (32 GB, with the full dataset and indexes occupying ~16 GB).

### Root Cause #1: Buffer Access Overhead (per-buffer cost + buffer count amplification)

DiskANN is slower per buffer access AND touches moderately more buffer pages per query than HNSW at equivalent recall. Each buffer access costs ~35% of CPU (hash lookup + PinBuffer + LWLock).

| Recall | HNSW Buf/Query | DA-R32 Buf/Query | Ratio | Source |
|--------|---------------|-----------------|-------|--------|
| ~0.98 | 1,686 | 2,314 | 1.4× | Single-query EXPLAIN BUFFERS |
| ~0.99 | 3,909 | 3,996 | 1.02× | Single-query EXPLAIN BUFFERS |
| ~0.997 | 7,067 | 9,105 | 1.29× | 500-query average (EXPLAIN BUFFERS with index isolation†) |

† Index isolation: competing indexes disabled via `UPDATE pg_index SET indisvalid = false` to ensure the query planner uses the intended index. This was necessary because pg_diskann's `amcostestimate` returns identical costs for all DiskANN indexes, causing the planner to pick the wrong one when multiple exist.

- Buffer count ratio: 1.02× at ~0.99 recall, 1.29× at ~0.997 recall, 1.4× at ~0.98 recall.
- Per-buffer throughput: HNSW 984 bufs/ms, DiskANN 630 bufs/ms (measured via EXPLAIN BUFFERS ÷ index scan latency). The 56% gap is attributed to Rust→C FFI overhead per buffer call (sigsetjmp + thread check + pgrx wrapper).
- At ~0.997: 1.29× buffer count × 1.56× per-buffer cost = 2.01× predicted gap. Observed gap: 1.9×.
- Page layout: HNSW stores vectors and neighbor lists on the same page (1 buffer read per hop). DiskANN stores them on separate pages (2 buffer reads per hop).

### Root Cause #2: Per-Query Heap Allocation (page faults)

| Index | Search Param | Page Faults (30s) | Cause |
|-------|-------------|-------------------|-------|
| HNSW | ef=200 | ~10 | PG palloc (stable) |
| DA-R32 | L=400 | 140,763 | NeighborPriorityQueue realloc (39%) |
| DA-R64 | L=200 | 161,943 | NeighborPriorityQueue realloc (44%) |

- DiskANN allocates `NeighborPriorityQueue` and visited-set `HashMap` dynamically per query.
- These grow via realloc/rehash, touching fresh virtual pages → 130K–162K minor faults per 30s.
- The deallocation path (`cfree → brk → unmap_page_range`) unmaps pages that get re-faulted next query.
- HNSW uses PG palloc (C memory context) — stable, no page faults.

### Root Cause #3: Extension Lifecycle Overhead

- Tokio async runtime created and destroyed per scan (~0.2% CPU but kernel overhead).
- Per-query telemetry emission via `ereport`.
- Individual buffer pin/unpin per neighbor (not batched).
- Rust→C FFI boundary crossed ~12,000 times per query (`sigsetjmp` + `check_active_thread` each time).

---

## 7. CPU Time Breakdown

We profiled each index configuration with `perf record -e cpu-clock -g -F 999` for 30 seconds under serial query load, then categorized every stack sample into three buckets:
- **EXTENSION** — pg_diskann extension code + PostgreSQL functions called from extension code (buffer prefetch, read, release, FFI wrappers)
- **CORE** — diskann library algorithm code (priority queue, visited set, distance computation)
- **PG** — PostgreSQL core functions not called from the extension (parser, planner, executor framework)

| Config | QPS | EXTENSION | CORE | PG | OTHER |
|--------|-----|-----------|------|----|-------|
| DA-R32 SV=150 | 169 | **74.5%** | 21.1% | 3.7% | 0.7% |
| DA-R32 SV=400 | 64 | **65.2%** | 33.2% | 1.4% | 0.2% |
| DA-R64 SV=75 | 168 | **74.5%** | 21.2% | 3.6% | 0.7% |
| DA-R64 SV=200 | 69 | **65.3%** | 32.8% | 1.6% | 0.3% |
| HNSW ef=200 | 127 | **0.0%** | 0.0% | 99.5% | 0.5% |

> HNSW shows 0% EXTENSION and 0% CORE because pgvector is a C extension compiled directly into the PostgreSQL binary — its code executes inside the `postgres` process as native PG functions, so all CPU is attributed to the PG category. In contrast, pg_diskann is a Rust/pgrx extension loaded as a separate shared library (`pg_diskann.so`), making its code distinguishable in profiling stacks.

65–75% of DiskANN's CPU samples fall in extension-controlled code paths (buffer prefetch, read, release, FFI wrappers).

### Top Extension Hotspots

| Subcategory | % CPU | What It Is |
|------------|-------|-----------|
| Buffer prefetch | 26–29% | PrefetchSharedBuffer → hash_search |
| Next results / distance | 15–19% | ANNPager::next_results + AVX-512 cosine |
| Buffer read (data pages) | 11–14% | ReadBuffer for vector data |
| Neighbor reading logic | 6–7% | Extension-side neighbor access |
| Buffer release | 3.1–3.3% | UnlockReleaseBuffer calls |
| Priority queue (CORE) | 6–10% | NeighborPriorityQueue::insert (sorted array) |
| Visited set (CORE) | 3.5–4.5% | HashMap + SipHash + rehash |

---

## 8. Optimization Plan — How We Are Addressing This

Optimizations below are prioritized by the CPU% and page-fault counts measured in profiling (Sections 6–7).

### Priority 0 — High Impact (extension code changes)

| # | Optimization | Target | Est. Impact | Effort | Where |
|---|-------------|--------|------------|--------|-------|
| 1 | Pre-allocate priority queue + visited set | 130K+ page faults/30s | Eliminate page faults | Low | Upstream (diskann lib) |
| 2 | Reduce PrefetchSharedBuffer calls | 26–29% CPU | 5–10% CPU reduction | Medium | Extension (pg_diskann) |
| 3 | Batch buffer pin/unpin | 14–17% CPU | 3–5% CPU reduction | Medium | Extension (pg_diskann) |
| 4 | Pre-allocate neighbor list Vec | 0.6–0.8% + page faults | 0.5–1% + fewer faults | Low | Extension (pg_diskann) |
| 5 | Fix amcostestimate for multiple indexes | Correctness bug | Correct index selection | Low | Extension (pg_diskann) |

### Priority 1 — Medium Impact (design changes)

| # | Optimization | Target | Est. Impact | Effort | Where |
|---|-------------|--------|------------|--------|-------|
| 6 | Pre-size HashMap + replace SipHash with FxHash | 3.5–4.5% CPU | 2–3% reduction | Low-Med | Upstream (diskann lib) |
| 7 | Pool/reuse SearchScratch + Tokio runtime | Per-scan alloc overhead | Reduce page faults | Medium | Both |
| 8 | C shim for hot buffer loop | 56% bufs/ms gap vs HNSW | Up to 30% latency reduction | High | Extension (pg_diskann) |
| 9 | Eliminate redundant TOAST fetch (NoQuantizer) | 0.4–1.0% CPU | 0.4–1.0% reduction | Med-High | Extension (pg_diskann) |

### Priority 2 — Longer Term

| # | Optimization | Target | Est. Impact | Where |
|---|-------------|--------|------------|-------|
| 10 | Page layout co-location (vectors near neighbors) | Buffer locality | TBD (requires prototype) | Extension |
| 11 | Quantization (SQ/PQ) for reduced buffer footprint | Buffer count | 2–4× fewer pages | Both |
| 12 | Async/deferred telemetry | Tail latency | Minimal CPU | Extension |

---

## 9. Expected Outcome After Optimizations

If the P0 + P1 optimizations are implemented:

| Metric | Current | After P0+P1 (estimated) | Notes |
|--------|---------|------------------------|-------|
| DA-R32 QPS at ~0.99 recall | 193 | ~280–350 | Reduce buffer calls + eliminate page faults |
| DA-R64 QPS at ~0.99 recall | 191 | ~270–340 | Same optimizations |
| HNSW/DiskANN gap | 1.36× | ~1.0–1.2× | Based on profiling attribution of optimizable code paths |
| Page faults per 30s | 130K–162K | ~0 | Pre-allocation eliminates all |
| Buffer efficiency (bufs/ms) | 630 | ~800–900 | C shim closes gap with HNSW's 984 |

P0 items (pre-allocation, prefetch reduction, buffer batching) target code paths accounting for 70%+ of the measured extension overhead. The C shim (P1) targets the 56% per-buffer efficiency gap between pg_diskann (630 bufs/ms) and pgvector (984 bufs/ms).
