# pg_diskann Performance Summary

**Consolidated findings from 8 benchmark rounds, 5 datasets, CPU profiling, and release-build validation**

Infrastructure: PostgreSQL 17.7, pgvector 0.8.1, pg_diskann 0.6.3 | Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM)

---

## 1. Current State — Absolute Performance Numbers

All numbers from VM-PG-Rel (PostgreSQL compiled with release flags `-O2`), Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10).

### Headline: QPS & Latency at Matched Recall

| Recall | Index | Param | QPS | P50 (ms) | P95 (ms) | P99 (ms) |
|--------|-------|-------|-----|----------|----------|----------|
| ~0.89 | HNSW m=32 | ef=10 | **1,104** | 0.87 | 1.26 | 1.45 |
| ~0.89 | DiskANN R=32 | L=10 | 847 | 1.15 | 1.52 | 1.73 |
| ~0.94 | HNSW m=32 | ef=20 | **810** | 1.21 | 1.71 | 1.97 |
| ~0.94 | DiskANN R=64 | L=10 | 547 | 1.79 | 2.38 | 2.80 |
| ~0.976 | HNSW m=32 | ef=40 | **540** | 1.85 | 2.47 | 2.77 |
| ~0.978 | DiskANN R=32 | L=75 | 331 | 3.04 | 3.62 | 3.88 |
| ~0.98 | DiskANN R=64 | L=30 | 362 | 2.75 | 3.52 | 4.01 |
| **~0.991** | **HNSW m=32** | **ef=100** | **263** | **3.84** | **5.07** | **5.36** |
| **~0.989** | **DiskANN R=32** | **L=150** | **193** | **5.23** | **6.27** | **6.60** |
| **~0.992** | **DiskANN R=64** | **L=75** | **191** | **5.25** | **6.71** | **7.10** |
| ~0.997 | HNSW m=32 | ef=200 | **141** | 7.17 | 9.42 | 9.93 |
| ~0.997 | DiskANN R=64 | L=200 | 75 | 13.43 | 18.65 | 20.05 |
| ~0.999 | HNSW m=32 | ef=512 | **61** | 16.70 | 21.67 | 22.77 |
| ~0.999 | DiskANN R=64 | L=400 | 33 | 30.42 | 43.65 | 47.71 |

### The Key Gap at ~0.99 Recall

| Metric | HNSW (ef=100) | DiskANN R=32 (L=150) | DiskANN R=64 (L=75) | Gap |
|--------|--------------|---------------------|---------------------|-----|
| QPS | **263** | 193 | 191 | HNSW is **1.36–1.38×** faster |
| P50 latency | **3.84 ms** | 5.23 ms | 5.25 ms | DiskANN is **1.39 ms slower** (+36%) |
| P99 latency | **5.36 ms** | 6.60 ms | 7.10 ms | DiskANN is **1.24–1.74 ms slower** (+23–32%) |

The absolute P50 gap is **1.39 ms** at ~0.99 recall. This gap grows at higher recall:

| Recall | HNSW P50 | DA-R64 P50 | Absolute Gap | Relative Gap |
|--------|----------|-----------|-------------|-------------|
| ~0.94 | 1.21 ms | 1.79 ms | 0.58 ms | 1.48× |
| ~0.98 | 1.85 ms | 2.75 ms | 0.90 ms | 1.49× |
| ~0.99 | 3.84 ms | 5.25 ms | **1.41 ms** | 1.37× |
| ~0.997 | 7.17 ms | 13.43 ms | **6.26 ms** | 1.87× |
| ~0.999 | 16.70 ms | 30.42 ms | **13.72 ms** | 1.82× |

**At ~0.99 recall, the gap is ~1.4 ms. At ~0.997+ recall, it balloons to 6–14 ms because DiskANN's beam search work grows super-linearly with L.**

Both our results and the independent test (8 cores, 64 GB RAM) confirm the same pattern: HNSW above DiskANN at every recall level. DiskANN QPS degrades super-linearly — 847 QPS at L=10 → 193 at L=150 → 69 at L=400 (a 12× QPS drop for 40× L increase). Both indexes collapse in QPS at very high recall (>0.998).

![Recall vs QPS — Release Build](../results_round3_vm3/plots/01_recall_vs_qps.png)

![P50 Latency vs Recall](../results_round3_vm3/plots/04_recall_vs_p50.png)

---

## 2. Did Release Build Close the Gap?

We expected that compiling PostgreSQL with `-O2` release flags would reduce the absolute latency gap between HNSW and DiskANN. Here is what happened:

| Index | Param | Debug PG QPS | Release PG QPS | Δ QPS | Debug P50 | Release P50 | Δ P50 |
|-------|-------|-------------|---------------|-------|-----------|-------------|-------|
| HNSW | ef=40 | 505 | 540 | **+7%** | 1.97 ms | 1.85 ms | **−0.12 ms** |
| HNSW | ef=100 | 250 | 263 | **+5%** | 4.02 ms | 3.84 ms | **−0.18 ms** |
| HNSW | ef=200 | 138 | 141 | **+2%** | 7.30 ms | 7.17 ms | **−0.13 ms** |
| DA-R32 | L=150 | 191 | 193 | **+1%** | 5.28 ms | 5.23 ms | −0.05 ms |
| DA-R64 | L=75 | 194 | 191 | **−1%** | 5.18 ms | 5.25 ms | +0.07 ms |
| DA-R64 | L=200 | 74 | 75 | **+1%** | 13.57 ms | 13.43 ms | −0.14 ms |

### Why Release Build Helped HNSW More Than DiskANN

- **HNSW (pgvector)** is written in **C**, compiled directly into the PG binary. It benefits fully from `-O2` (function inlining, loop unrolling, register allocation). Result: **+2–7% QPS improvement.**
- **DiskANN (pg_diskann)** is written in **Rust**, compiled separately as `pg_diskann.so` with Rust's own release optimizations already applied. PG's `-O2` only affects the C buffer manager functions called via FFI — not the extension's hot path. Result: **±1% (noise).**

**The 1.39 ms P50 gap at ~0.99 recall did NOT shrink with release build.** The gap is structural, not a compiler optimization issue.

---

## 3. Cross-Dataset Summary — HNSW vs DiskANN at Matched Recall

Consolidated from Rounds 3–8 across 5 datasets:

| Dataset | Dim | Recall | HNSW (ef) | DA-R64 (L) | HNSW QPS | DA-R64 QPS | HNSW P50 | DA-R64 P50 | HNSW Advantage |
|---------|-----|--------|-----------|-----------|----------|-----------|----------|-----------|----------------|
| Cohere 1M | 768 | ≈0.992 | ef=100 | L=100 | 253 | 153 | 4.01 ms | 6.55 ms | **1.65×** |
| Cohere 1M | 768 | ≈0.997 | ef=200 | L=200 | 140 | 76 | 7.21 ms | 13.14 ms | **1.84×** |
| Cohere 10M | 768 | ≈0.993 | ef=200 | L=150 | 126 | 89 | 8.02 ms | 11.18 ms | **1.42×** |
| Bioasq 1M | 1024 | ≈0.95 | ef=200 | L=100 | 150 | 145 | 6.59 ms | 6.79 ms | **1.03×** |
| Bioasq 1M | 1024 | ≈0.975 | ef=400 | L=200 | 83 | 76 | 11.94 ms | 12.82 ms | **1.09×** |
| GIST 1M | 960 | ≈0.989 | ef=200 | L=150 | 109 | 90 | 9.64 ms | 11.82 ms | **1.21×** |
| Glove 1M | 200 | ≈0.94 | ef=200 | L=200 | 169 | 74 | 6.03 ms | 13.36 ms | **2.28×** |
| Glove 1M | 200 | ≈0.96 | ef=400 | L=400 | 90 | 29 | 11.34 ms | 33.00 ms | **3.10×** |

**Pattern:**
- HNSW wins every comparison.
- Gap is **widest on low-dim** (Glove 200d: up to 3.1×) and **narrowest on high-dim** (Bioasq 1024d: ~1.03×).
- Gap **widens at higher recall** within the same dataset.

![Cross-Dataset Recall vs QPS](../bottleneck_plots/01_cross_dataset_recall_vs_qps.png)

![HNSW Advantage vs Dimension](../bottleneck_plots/02_hnsw_advantage_vs_dimension.png)

---

## 4. Concurrent Scaling

Both indexes scale well on 32 vCPUs, but HNSW scales more efficiently:

| Index | Param | Recall | C=1 QPS | C=32 QPS | Scale Factor | Efficiency |
|-------|-------|--------|---------|----------|-------------|-----------|
| HNSW m=32 | ef=100 | 0.992 | 253 | 6,624 | **26.2×** | 82% |
| HNSW m=32 | ef=200 | 0.997 | 136 | 3,742 | **27.5×** | 86% |
| DA-R32 | L=150 | 0.989 | 190 | 4,563 | **24.0×** | 75% |
| DA-R64 | L=75 | 0.992 | 195 | 4,631 | **23.7×** | 74% |

- HNSW: **82–86% parallel efficiency** (near-linear to C=16, diminishing at C=32).
- DiskANN: **74–75% efficiency** — slightly lower due to more scattered buffer page accesses.
- **The HNSW/DiskANN gap ratio persists under concurrency** — the bottleneck is per-query, not contention-related.
- At C=32, HNSW's lead actually **widens** (1.85× vs 1.65× serial at ≈0.992 recall).

![Concurrent QPS](../results_round3_vm3/plots/09_concurrent_qps.png)

![Concurrent Scaling Curves](../results_round3_vm3/plots/10_concurrent_scaling.png)

---

## 5. Top Bottlenecks — Ranked by Impact

Based on 8 benchmark rounds and 3 rounds of Linux `perf` profiling (CPU-clock flamegraphs, page-fault analysis, wait-event sampling):

### Bottleneck #1: Buffer Manager Amplification (Dominant — 60–70% of the gap)

DiskANN touches **more buffer pages per query** than HNSW at equivalent recall. Each buffer access costs ~35% of total CPU (`hash_search_with_hash_value` + `PinBuffer` + `LWLock`).

| Recall | HNSW Bufs/Query | DA-R32 Bufs/Query | Ratio |
|--------|----------------|------------------|-------|
| ~0.98 | 1,686 | 2,314 | **1.4×** |
| ~0.99 | 2,928 | 4,019 | **1.4×** |
| ~0.997 | 2,928 | 9,070 | **3.1×** |

**Root cause:** HNSW co-locates vectors with neighbor lists on the same page (1 read = vector + neighbors). DiskANN stores them separately (2 reads per hop). Additionally, DiskANN's beam search visits more nodes to reach the same recall.

**Buffer throughput gap:** HNSW processes **984 bufs/ms** vs DiskANN's **630 bufs/ms** — a 56% efficiency gap due to Rust→C FFI overhead per buffer access.

### Bottleneck #2: Per-Query Heap Allocation & Page Faults

| Index | Param | Page Faults (30s) | Primary Cause |
|-------|-------|------------------|---------------|
| HNSW | ef=200 | ~10 | PG palloc (stable) |
| DA-R32 | L=400 | **140,763** | NeighborPriorityQueue realloc (39%) |
| DA-R64 | L=200 | **161,943** | HashMap reserve_rehash (44%) |

DiskANN allocates `NeighborPriorityQueue` and visited-set `HashMap` dynamically per query. These grow via realloc/rehash, touching fresh virtual pages. HNSW uses PG `palloc` (C memory context) — stable, no page faults.

### Bottleneck #3: Algorithmic Bookkeeping Overhead

Functions unique to DiskANN with no HNSW equivalent:

| Function | % CPU | Description |
|----------|-------|-------------|
| `NeighborPriorityQueue::insert` | **6.3%** | Beam search candidate management (sorted array) |
| `hash_one::<&u32>` + `HashMap::insert` | **2.9%** | Visited-set hashing (Rust SipHash) |
| `RawTable::reserve_rehash` | **1.6%** | Hashbrown dynamic resizing |
| `get_neighbors` | **1.4%** | Reading edge lists from index pages |
| PGRX thread check | **0.5%** | Safety overhead per FFI call |
| **Total** | **~12.7%** | Unique DiskANN algorithmic overhead |

### Bottleneck #4: Flat Beam Search vs Hierarchical Search

This is the fundamental algorithmic difference. DiskANN uses a flat beam search (Vamana) — maintaining a candidate list of size L, greedily expanding the closest unvisited node. HNSW uses a multi-layer search — starting at the top layer (very sparse), descending layer-by-layer.

The hierarchical approach lets HNSW **prune the search space early**. DiskANN must do all pruning in a single flat layer, requiring more distance computations to reach the same recall.

This manifests as:
- **DiskANN's work grows super-linearly with recall target** (L=10→L=400 = 40× parameter but QPS drops 24×)
- **HNSW's work grows more linearly** (ef=10→ef=512 = 51× parameter but QPS drops 18×)

### Bottleneck #5: Dimension-Dependent Overhead

The gap shrinks dramatically at higher dimensions:

| Dimension | Dataset | HNSW Advantage at ~0.96 recall |
|-----------|---------|-------------------------------|
| 200 | Glove | **3.10×** |
| 768 | Cohere | **1.63×** |
| 960 | GIST | **1.22×** |
| 1024 | Bioasq | **1.09×** |

At 1024 dimensions, distance computation dominates (~90%+ of query time), erasing HNSW's structural advantage. Both algorithms become "distance-compute-bound."

---

## 6. CPU Time Decomposition (Flamegraph Summary)

At ~0.992 recall, Cohere 1M:

| Category | HNSW m=32 (ef=100) | DiskANN R=32 (L=150) | DiskANN R=64 (L=75) |
|----------|-------------------|---------------------|---------------------|
| **Distance Computation** | 24.0% | 18.6% | 18.7% |
| **PG Buffer Manager** | 36.4% | 35.1% | 33.4% |
| **TOAST Decompression** | 11.1% | 0% | 0% |
| **Graph Traversal** | 11.0% | 9.0% | 9.7% |
| **Visited Set / Hashing** | 3.3% | 4.5% | 4.7% |
| **Priority Queue** | — | 6.3% | 6.4% |
| **Memory Ops** | 1.3% | 4.4% | 4.3% |
| **Other** | ~12.9% | ~22.1% | ~22.8% |

**Key observations:**
- PG buffer manager is the #1 CPU consumer for **both** indexes (~35%).
- DiskANN saves ~11% by avoiding TOAST decompression (vectors inline in index pages).
- DiskANN uses AVX-512 for distance computation (18.6%) vs HNSW's scalar/SSE (24.0%).
- But DiskANN adds priority queue (6.3%) + hashing overhead (4.5%) + more buffer calls per query.

### EXTENSION / CORE / PG Decomposition

Round 3 profiling decomposed DiskANN CPU time into **EXTENSION** (pg_diskann code + PG calls it makes), **CORE** (diskann library algorithm), and **PG** (PostgreSQL core) categories:

| Config | QPS | EXTENSION | CORE | PG | OTHER |
|--------|-----|-----------|------|----|-------|
| DA-R32 SV=150 | 169 | **74.5%** | 21.1% | 3.7% | 0.7% |
| DA-R32 SV=400 | 64 | **65.2%** | 33.2% | 1.4% | 0.2% |
| DA-R64 SV=75 | 168 | **74.5%** | 21.2% | 3.6% | 0.7% |
| DA-R64 SV=200 | 69 | **65.3%** | 32.8% | 1.6% | 0.3% |
| HNSW ef=200 | 127 | **0.0%** | 0.0% | 99.5% | 0.5% |

**65–75% of DiskANN's CPU is in extension-controlled code** (buffer prefetch, read, release, FFI wrappers). This is the code the pg_diskann team can directly optimize.

### Top Extension Hotspots

| Subcategory | % CPU | What It Is |
|------------|-------|----------|
| Buffer prefetch | 26–29% | PrefetchSharedBuffer → hash_search |
| Next results / distance | 15–19% | ANNPager::next_results + AVX-512 cosine |
| Buffer read (data pages) | 11–14% | ReadBuffer for vector data |
| Neighbor reading logic | 6–7% | Extension-side neighbor access |
| Buffer release | 3.1–3.3% | UnlockReleaseBuffer calls |
| Priority queue (CORE) | 6–10% | NeighborPriorityQueue::insert (sorted array) |
| Visited set (CORE) | 3.5–4.5% | HashMap + SipHash + rehash |

### Extension Lifecycle Overhead

Additional per-scan overheads unique to pg_diskann:

- **Tokio async runtime** created and destroyed per scan (~0.2% CPU but kernel overhead).
- **Per-query telemetry** emission via `ereport`.
- **Individual buffer pin/unpin** per neighbor (not batched).
- **Rust→C FFI boundary** crossed **~12,000 times per query** (`sigsetjmp` + `check_active_thread` each time).
- **Deallocation churn:** `cfree → brk → unmap_page_range` unmaps pages that get re-faulted next query.

---

## 7. Optimization Plan — How We Are Addressing the Bottlenecks

### Priority 0 — High Impact (extension code changes)

| # | Optimization | Bottleneck Addressed | Est. Impact | Effort | Where |
|---|-------------|---------------------|------------|--------|-------|
| 1 | **Pre-allocate priority queue + visited set** | #2 (page faults) | Eliminate 130K+ page faults/30s | Low | Upstream (diskann lib) |
| 2 | **Reduce PrefetchSharedBuffer calls** | #1 (buffer amplification) | 5–10% CPU reduction | Medium | Extension (pg_diskann) |
| 3 | **Batch buffer pin/unpin** | #1 (buffer amplification) | 3–5% CPU reduction | Medium | Extension (pg_diskann) |
| 4 | **Pre-allocate neighbor list Vec** | #2 (allocations) | 0.5–1% + fewer faults | Low | Extension (pg_diskann) |
| 5 | **Fix amcostestimate for multiple indexes** | Correctness | Correct index selection | Low | Extension (pg_diskann) |

### Priority 1 — Medium Impact (design changes)

| # | Optimization | Bottleneck Addressed | Est. Impact | Effort | Where |
|---|-------------|---------------------|------------|--------|-------|
| 6 | **Replace SipHash with FxHash + pre-size HashMap** | #3 (hashing overhead) | 2–3% CPU reduction | Low-Med | Upstream (diskann lib) |
| 7 | **Pool/reuse SearchScratch + Tokio runtime** | #2 (per-scan alloc) | Reduce page faults | Medium | Both |
| 8 | **C shim for hot buffer loop** | #1 (FFI overhead) | Up to 30% latency reduction | High | Extension (pg_diskann) |
| 9 | **Eliminate redundant TOAST fetch (NoQuantizer)** | CPU waste | 0.4–1.0% reduction | Med-High | Extension (pg_diskann) |

### Priority 2 — Longer Term (architecture changes)

| # | Optimization | Bottleneck Addressed | Est. Impact | Effort | Where |
|---|-------------|---------------------|------------|--------|-------|
| 10 | **Page layout co-location** (vectors near neighbors) | #1 (buffer locality) | Potentially large | High | Extension |
| 11 | **Quantization (SQ/PQ)** for reduced buffer footprint | #1 (buffer count) | 2–4× fewer pages | High | Both |
| 12 | **Async/deferred telemetry** | Tail latency | Minimal | Low | Extension |

---

## 8. Expected Outcome After Optimizations

If P0 + P1 optimizations are implemented:

| Metric | Current | Target (P0+P1) | Notes |
|--------|---------|---------------|-------|
| DA-R32 QPS at ~0.99 recall | 193 | **~280–350** | Reduce buffer calls + eliminate page faults |
| DA-R64 QPS at ~0.99 recall | 191 | **~270–340** | Same optimizations |
| HNSW / DiskANN gap | 1.36× | **~1.0–1.2×** | Close to parity at moderate recall |
| P50 latency gap at ~0.99 | 1.39 ms | **~0.3–0.5 ms** | Buffer efficiency + pre-allocation |
| Page faults per 30s | 130K–162K | **~0** | Pre-allocation eliminates all |
| Buffer efficiency (bufs/ms) | 630 | **~800–900** | C shim closes gap with HNSW's 984 |

**After these optimizations, the remaining bottleneck shifts from buffer manager overhead to pure algorithmic efficiency — at that point, quantization and page layout co-location become the next targets.**

---

## 9. Latency Percentile Analysis

The combined latency plot shows P50/P95/P99/P99.9 percentiles across all indexes and search parameters:

![Combined Latency](../results_round3_vm3/plots/08_combined_latency.png)

![Recall vs P99](../results_round3_vm3/plots/06_recall_vs_p99.png)

Key observations:
- DiskANN P99 latency is consistently **1.2–1.5× higher** than HNSW at matched recall.
- The P99/P50 ratio remains stable (~1.3–1.4×) for both indexes — tail latency tracks median proportionally.
- Under concurrency (C=32), P99 inflation is more pronounced for DiskANN (2.17× P99 increase for R32 vs 1.71× for HNSW at ~0.99 recall) due to more scattered buffer page accesses under contention.

---

## 10. What's NOT Causing the Gap

Factors we investigated and ruled out:

| Factor | Status | Evidence |
|--------|--------|---------|
| Debug vs release PG build | **Not the cause** | Release build helped HNSW (+5%) but not DiskANN (±1%). Gap unchanged. |
| I/O waits (disk) | **Not the cause** | Zero I/O waits — all data fits in shared_buffers (32 GB). |
| Lock contention | **Not the cause** | Zero lock waits in pg_stat_activity. LWLock CPU is 3–6% for both. |
| SIMD distance computation | **Not the cause** | DiskANN uses AVX-512 (faster per-op than HNSW's SSE). |
| VM instance variation | **Not the cause** | Reproduced on 2 separate Azure VMs within ±3%. |
| Different recall levels (prior VDB benchmarks) | **Methodology flaw** | Prior VectorDBBench results compared HNSW at 0.998 recall vs DiskANN at 0.989 recall. When matched at the same recall, HNSW wins 1.36–1.88×. |

---

## 11. Build Time & Index Size

| Index | Build Time | Index Size | Notes |
|-------|-----------|-----------|-------|
| HNSW m=32 | 266s | 3.8 GB | m=32, ef_construction=256 |
| DiskANN R=32 | 292s | 4.0 GB | max_neighbors=32, l_value_ib=200 |
| DiskANN R=64 | 451s | 4.2 GB | max_neighbors=64, l_value_ib=200 |

At higher dimensions, DiskANN has a **significant index size advantage**:

| Dataset | Dim | HNSW Size | DA-R64 Size | DA Saving |
|---------|-----|----------|------------|----------|
| Cohere 1M | 768 | 3.8 GB | 4.2 GB | −11% (larger) |
| GIST 1M | 960 | **7.5 GB** | 4.2 GB | **44% smaller** |
| Bioasq 1M | 1024 | **7.6 GB** | 8.0 GB | −5% (similar) |

---

## 12. Untested Scenarios That Could Change the Picture

| Scenario | Why DiskANN might win | Status |
|----------|----------------------|--------|
| Index exceeds shared_buffers | Bounded-degree graph → predictable I/O | **Not tested** |
| Very large scale (50M+ vectors) | O(1) memory per node, linear build | Partially (10M — HNSW still wins) |
| Memory-constrained VM (32 GB RAM) | Forces disk I/O where DiskANN excels | **Not tested** |
| Higher max_neighbors (R=128+) | Better recall at lower L | **Not tested** |
| Quantized search + rerank | Compressed in-memory graph + disk rerank | Tested (Round 2: +15% latency overhead) |

---

## 13. Bottom Line

**At ~0.99 recall on Cohere 1M (768-dim), with all data in memory:**

- HNSW delivers **263 QPS / 3.84 ms P50** — DiskANN delivers **191–193 QPS / 5.23–5.25 ms P50**.
- The **1.39 ms absolute gap** is structural: caused by more buffer page accesses per query, dynamic memory allocation, and flat beam search overhead.
- The gap **did not shrink** with PG release builds (DiskANN's Rust code was already optimized).
- The gap **narrows at high dimensions** (nearly tied at 1024-dim) and **widens at low dimensions** (3× at 200-dim).

**Concrete optimizations targeting buffer batching, pre-allocation, and FFI overhead can close the gap to ~1.0–1.2× at moderate recall. After that, quantization and page layout become the next frontier.**

---

*Data sources: [VM-PG-Rel benchmark](../results_round3_vm3/report_round3_vm3.md) | [Profiling analysis](../profiling_analysis.md) | [Bottleneck analysis](../bottleneck_analysis.md) | [Rounds 3–8 reports](../report_round3/report_round3/00_config_summary.md)*
