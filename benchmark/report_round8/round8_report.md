# Round 8: Concurrency Sweep — Cohere 1M (768-dim)

**Date:** 2025-07-03  
**VM:** Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe storage)  
**PostgreSQL 17.7** · pgvector 0.8.1 · pg_diskann 0.6.3  
**Dataset:** Cohere-Medium-1M — 1,000,000 vectors, 768 dimensions, cosine distance, 1,000 queries, k=10

## Motivation

Rounds 1–7 tested serial (single-thread) query performance only. The bottleneck analysis after Round 7 identified a key hypothesis: **DiskANN's graph structure might scale better under concurrent load** due to tighter memory access patterns and less cache contention vs. HNSW's wider fanout. VectorDBBench data supported this — DiskANN lost every serial test but won every concurrent test.

Round 8 adds **concurrency levels [1, 4, 8, 16, 32]** to the sweep on the same Cohere 1M dataset used in Round 3, enabling direct serial-vs-concurrent comparisons.

## Configuration

| Parameter | Value |
|---|---|
| Indexes | hnsw_m32 (m=32, ef_construction=256), diskann_r32 (R=32), diskann_r64 (R=64) |
| Serial search params | HNSW: ef_search ∈ {10,20,40,64,100,128,200,256,400,512} |
| | DiskANN-r32: search_list_size ∈ {10,20,30,50,75,100,150,200,300,400} |
| | DiskANN-r64: search_list_size ∈ {10,20,30,50,75,100,150,200,300,400} |
| Concurrency levels | 1, 4, 8, 16, 32 threads |
| Concurrent duration | 30 seconds per level per param per index |
| Runs (serial) | 5 per param, report median |
| PG tuning | shared_buffers=32GB, effective_cache_size=96GB, huge_pages=on, jit=off |

## Build Performance

| Index | Build Time (s) | Index Size |
|---|---|---|
| hnsw_m32 | 255.3 | 3,906 MB |
| diskann_r32 | 284.5 | 4,080 MB |
| diskann_r64 | 443.6 | 4,254 MB |

Build times are consistent with Round 3 (same dataset). All indexes fit in shared_buffers (32 GB), so all queries are in-memory for all tests.

---

## 1. Serial Results (Baseline)

Serial results serve as a baseline and cross-check against Round 3.

| Index | Param | QPS | Recall@10 | P50 (ms) | P99 (ms) |
|---|---|---|---|---|---|
| **hnsw_m32** | 10 | 1,059 | 0.8870 | 0.92 | 1.56 |
| | 40 | 511 | 0.9761 | 1.95 | 2.88 |
| | 100 | 253 | 0.9917 | 4.01 | 5.59 |
| | 200 | 140 | 0.9970 | 7.21 | 10.04 |
| | 400 | 74 | 0.9984 | 13.74 | 18.82 |
| | 512 | 60 | 0.9988 | 16.99 | 23.15 |
| **diskann_r32** | 10 | 849 | 0.8923 | 1.14 | 1.74 |
| | 50 | 441 | 0.9655 | 2.27 | 3.10 |
| | 100 | 271 | 0.9832 | 3.72 | 4.63 |
| | 200 | 148 | 0.9911 | 6.85 | 8.64 |
| | 400 | 69 | 0.9954 | 14.59 | 19.64 |
| **diskann_r64** | 10 | 569 | 0.9443 | 1.73 | 2.57 |
| | 50 | 263 | 0.9888 | 3.78 | 5.07 |
| | 100 | 153 | 0.9932 | 6.55 | 9.08 |
| | 200 | 76 | 0.9970 | 13.14 | 19.37 |
| | 400 | 34 | 0.9987 | 29.54 | 45.19 |

**Serial ranking (same as all prior rounds):** HNSW > DiskANN-r32 > DiskANN-r64 at every recall level.

![Serial Recall vs QPS](plots/01_recall_vs_qps.png)

---

## 2. Concurrent Results — The Complete Picture

### 2.1 Peak Concurrent QPS (C=32)

| Index | Param | Recall@10 | Serial QPS | C=32 QPS | Speedup | P50 (ms) | P99 (ms) |
|---|---|---|---|---|---|---|---|
| **hnsw_m32** | 10 | 0.8870 | 1,059 | 12,423 | 11.7× | 2.21 | 7.38 |
| | 40 | 0.9762 | 511 | 11,061 | 21.7× | 2.68 | 6.50 |
| | 100 | 0.9917 | 253 | 6,560 | 26.0× | 4.71 | 9.63 |
| | 200 | 0.9970 | 140 | 3,646 | 26.0× | 8.62 | 15.92 |
| | 400 | 0.9984 | 74 | 2,015 | 27.2× | 15.77 | 27.21 |
| | 512 | 0.9988 | 60 | 1,610 | 26.9× | 19.81 | 33.19 |
| **diskann_r32** | 10 | 0.8924 | 849 | 10,966 | 12.9× | 2.54 | 7.25 |
| | 50 | 0.9657 | 441 | 7,864 | 17.8× | 3.76 | 8.56 |
| | 100 | 0.9832 | 271 | 5,917 | 21.8× | 5.18 | 10.32 |
| | 200 | 0.9911 | 148 | 3,413 | 23.1× | 9.20 | 15.05 |
| | 400 | 0.9954 | 69 | 1,576 | 22.7× | 20.27 | 31.31 |
| **diskann_r64** | 10 | 0.9447 | 569 | 10,019 | 17.6× | 2.89 | 6.81 |
| | 50 | 0.9890 | 263 | 5,799 | 22.0× | 5.29 | 10.51 |
| | 100 | 0.9934 | 153 | 3,542 | 23.1× | 8.83 | 14.89 |
| | 200 | 0.9976 | 76 | 1,677 | 22.0× | 18.77 | 31.00 |
| | 400 | 0.9988 | 34 | 700 | 20.6× | 45.75 | 76.92 |

![Concurrent QPS by Index](plots/09_concurrent_qps.png)

### 2.2 Concurrency Scaling

| Index | Param | R@10 | C=1 | C=4 | C=8 | C=16 | C=32 | Scale (C32/C1) |
|---|---|---|---|---|---|---|---|---|
| hnsw_m32 | 100 | 0.992 | 250 | 863 | 1,732 | 3,379 | 6,560 | **26.3×** |
| hnsw_m32 | 200 | 0.997 | 136 | 508 | 1,026 | 1,835 | 3,646 | **26.7×** |
| hnsw_m32 | 400 | 0.998 | 74 | 277 | 555 | 1,015 | 2,015 | **27.2×** |
| diskann_r32 | 100 | 0.983 | 266 | 1,004 | 1,994 | 3,872 | 5,917 | **22.3×** |
| diskann_r32 | 200 | 0.991 | 147 | 558 | 1,113 | 2,164 | 3,413 | **23.3×** |
| diskann_r32 | 400 | 0.995 | 71 | 273 | 544 | 1,063 | 1,576 | **22.2×** |
| diskann_r64 | 100 | 0.994 | 150 | 584 | 1,175 | 2,289 | 3,542 | **23.5×** |
| diskann_r64 | 200 | 0.997 | 74 | 291 | 583 | 1,146 | 1,677 | **22.6×** |
| diskann_r64 | 400 | 0.999 | 33 | 131 | 263 | 507 | 700 | **21.1×** |

**Key observation:** All indexes scale near-linearly from C=1 to C=16 (showing ~16× improvement), then show diminishing returns at C=32 (due to 32 threads competing on 32 vCPUs + PG overhead). HNSW scales ~26–27× while DiskANN scales ~21–24×.

![Concurrent Scaling](plots/10_concurrent_scaling.png)

---

## 3. The Critical Question: Does DiskANN Overtake HNSW Under Concurrency?

**Answer: No.** HNSW maintains its lead at every recall level and every concurrency level.

### 3.1 Recall-Matched Head-to-Head at C=32

To compare fairly, we match by recall level (not by parameter value):

| Target Recall | HNSW QPS (C=32) | DA-r64 QPS (C=32) | HNSW Advantage |
|---|---|---|---|
| ~0.976 | 11,061 (ef=40) | — | — |
| ~0.987 | 9,051 (ef=64) | — | — |
| ~0.992 | 6,560 (ef=100) | 3,542 (L=100) | **1.85×** |
| ~0.995 | 5,280 (ef=128) | 2,364 (L=150) | **2.23×** |
| ~0.997 | 3,646 (ef=200) | 1,677 (L=200) | **2.17×** |
| ~0.998 | 3,033 (ef=256) | 1,016 (L=300) | **2.98×** |
| ~0.999 | 1,610 (ef=512) | 700 (L=400) | **2.30×** |

DiskANN-r32 at C=32 is even further behind (e.g., 5,917 QPS at R=0.983 vs HNSW's 6,560 at R=0.992).

### 3.2 Serial vs Concurrent Pareto Curves

![Serial vs Concurrent](plots/11_serial_vs_concurrent.png)

At C=32, the Pareto curves shift upward for all indexes, but the relative ranking does not change. HNSW's curve dominates in both serial and concurrent regimes.

### 3.3 DiskANN Advantage Ratio vs Concurrency

![DiskANN Advantage vs Concurrency](plots/13_da_advantage_vs_concurrency.png)

At no concurrency level does DiskANN overtake HNSW. The ratio (DA QPS / HNSW QPS) stays below 1.0 at all C levels.

---

## 4. Latency Under Concurrency

### 4.1 Latency Inflation from C=1 to C=32

| Index | Param | R@10 | P50 @C=1 | P50 @C=32 | P50 inflation | P99 @C=1 | P99 @C=32 | P99 inflation |
|---|---|---|---|---|---|---|---|---|
| hnsw_m32 | 100 | 0.992 | 4.05 | 4.71 | 1.16× | 5.64 | 9.63 | 1.71× |
| hnsw_m32 | 200 | 0.997 | 7.41 | 8.62 | 1.16× | 10.46 | 15.92 | 1.52× |
| diskann_r32 | 100 | 0.983 | 3.79 | 5.18 | 1.37× | 4.75 | 10.32 | 2.17× |
| diskann_r32 | 200 | 0.991 | 6.88 | 9.20 | 1.34× | 8.77 | 15.05 | 1.72× |
| diskann_r64 | 100 | 0.994 | 6.64 | 8.83 | 1.33× | 9.30 | 14.89 | 1.60× |
| diskann_r64 | 200 | 0.997 | 13.45 | 18.77 | 1.40× | 19.90 | 31.00 | 1.56× |

**P50 latency** inflates only 1.16–1.40× going from C=1 to C=32 — most of the throughput gain comes from parallelism, not from stretching individual queries.

**P99 latency** inflates 1.5–2.2× — the tail gets longer under contention, primarily from lock wait and scheduling jitter.

HNSW shows the least P50 inflation (1.16×) and DiskANN-r32 shows the most P99 inflation (2.17×).

![Concurrent Latency](plots/12_concurrent_latency.png)

---

## 5. Why HNSW Wins Under Concurrency Too

The hypothesis that DiskANN would overtake HNSW under concurrency was based on VectorDBBench data which used different infrastructure and software versions. In our controlled sweep:

### 5.1 Memory Access Patterns

Both indexes are **fully in-memory** (shared_buffers=32 GB, indexes ≤ 4.3 GB). At this scale, HNSW's wider neighbor lists (m=32 → 64 edges stored per node) don't cause cache misses because the entire graph fits in L3 cache territory (96 GB effective_cache_size). DiskANN's advantage (bounded-degree graph → tighter access pattern) is marginal when everything is cached.

### 5.2 Lock Contention

PostgreSQL's buffer manager uses per-page lightweight locks. HNSW's more predictable access pattern (always traverse from entry point → target neighborhood via a small number of hops) results in fewer lock collisions under concurrent access. DiskANN's wider beam search (search_list_size candidates maintained) may touch more distinct pages.

### 5.3 Scaling Efficiency

HNSW achieves 26–27× scale from C=1→C=32 (82–84% efficiency on 32 vCPUs), while DiskANN achieves 21–24× (66–75% efficiency). This suggests HNSW's per-query work distributes more cleanly across cores.

### 5.4 Low-Param Saturation at C=32

At low search params (ef=10, L=10), both indexes hit a QPS ceiling around 10,000–12,000 at C=32. This is the PG connection/scheduling overhead floor — per-query compute is so cheap that thread coordination dominates.

---

## 6. Cross-Round Comparison

### Serial QPS: Round 8 vs Round 3 (Same Dataset)

Round 3 and Round 8 both use Cohere 1M on the same VM. Serial results should match closely:

| Index | R@10 | Round 3 QPS | Round 8 QPS | Δ |
|---|---|---|---|---|
| hnsw_m32 | 0.992 | ~252 | 253 | <1% |
| diskann_r64 | 0.993 | ~153 | 153 | <1% |

Results are reproducible within noise. The VM and PG tuning are identical.

---

## 7. Operational Notes

### 7.1 VM Saturation During C=32

During the concurrent testing phase with 32 Python threads + 32 PG backends on the 32 vCPU VM, **SSH became completely unresponsive for ~15 minutes** (100% packet loss on ping). The VM recovered on its own and the benchmark completed successfully. This was CPU saturation, not OOM — all 32 cores were pegged by PG backends.

**Recommendation for future concurrent tests:** Use a larger VM (e.g., 64-vCPU) or cap concurrency at 16 on a 32-vCPU machine to maintain SSH access for monitoring.

### 7.2 Total Benchmark Duration

The full sweep (3 indexes × 10 params × 5 serial runs + 3 indexes × 10 params × 5 concurrency levels × 30s) took approximately **2 hours** (20:09 – 22:09 UTC).

---

## 8. Summary & Key Takeaways

| Finding | Detail |
|---|---|
| **HNSW wins serial** | 1.7–2.2× faster than DiskANN-r64 at matched recall (same as Rounds 1–7) |
| **HNSW wins concurrent** | 1.85–2.98× faster than DiskANN-r64 at C=32 at matched recall |
| **HNSW scales better** | 26–27× from C=1→C=32 vs DiskANN's 21–24× |
| **DiskANN never overtakes HNSW** | At no recall level and no concurrency level does DiskANN QPS exceed HNSW QPS |
| **Concurrency does not change ranking** | The Pareto frontier ordering is identical in serial and C=32 regimes |
| **All indexes scale well** | Near-linear scaling to C=16, diminishing returns at C=32 due to 32-vCPU limit |
| **P50 latency inflation is small** | Only 1.16–1.40× at C=32 vs C=1 |
| **P99 latency inflation is moderate** | 1.5–2.2× at C=32 vs C=1 |

### Implications for DiskANN Performance Improvement

Since concurrency alone does not help DiskANN close the gap, the remaining opportunities are:

1. **SSD/disk-spill scenarios:** DiskANN's bounded-degree graph is designed for efficient random I/O. Test with indexes larger than shared_buffers to activate DiskANN's core advantage.
2. **Larger scale (10M+ vectors):** DiskANN's O(1) memory per node (fixed degree) may show advantages at scale where HNSW's variable-degree nodes cause memory fragmentation.
3. **Quantization + reranking:** DiskANN with product quantization can compress the in-memory graph while reranking from full vectors on disk — this architecture isn't tested yet.
4. **pg_diskann tuning:** The current tests use default builds. Exploring `max_neighbors`, `num_threads`, and storage parameters may reveal better operating points.

---

## Appendix: All Plots

| # | Description | File |
|---|---|---|
| 00 | Config summary | `plots/00_config_summary.png` |
| 01 | Recall vs QPS (serial) | `plots/01_recall_vs_qps.png` |
| 02 | Build time & index size | `plots/02_build_time_and_size.png` |
| 03 | Recall-QPS-Size bubble | `plots/03_recall_qps_bubble.png` |
| 04 | Recall vs P50 | `plots/04_recall_vs_p50.png` |
| 05 | Recall vs P95 | `plots/05_recall_vs_p95.png` |
| 06 | Recall vs P99 | `plots/06_recall_vs_p99.png` |
| 07 | Recall vs P999 | `plots/07_recall_vs_p999.png` |
| 08 | Combined latency breakdown | `plots/08_combined_latency.png` |
| 09 | Concurrent QPS by index | `plots/09_concurrent_qps.png` |
| 10 | Concurrency scaling curves | `plots/10_concurrent_scaling.png` |
| 11 | Serial vs C=32 Pareto overlay | `plots/11_serial_vs_concurrent.png` |
| 12 | Concurrent P50/P99 latency | `plots/12_concurrent_latency.png` |
| 13 | DiskANN advantage ratio vs C | `plots/13_da_advantage_vs_concurrency.png` |
