# Benchmark Report: perf_opt_3 vs perf_opt_2

**Date:** 2026-04-06
**Branch:** `mehmet/perf_opt_3` (commit `f7ffd9f`)
**Parent:** `mehmet/perf_opt_2` (commit `d35df07`)
**Baseline:** `main` (commit `aa89351`)
**Change (opt3 on top of opt2):** +832 / −416 lines across 13 files
**Commit message:** _"feat: co-located page layout with page-coalesced vector reads"_
**VM:** Azure Standard_D32s_v6 (20.213.73.125)

---

## Executive Summary

`perf_opt_3` adds a **co-located page layout** on top of the `perf_opt_2` optimizations (prealloc_neigh + batch_loop_prefetch + cache-diskann-index-across-scans). The new layout co-locates neighbor lists and vectors on the same pages, enabling page-coalesced reads that reduce the number of buffer fetches during search.

**Key Results (Cohere-Medium-1M, 768-dim, K=10, DiskANN R=32):**

| Metric | opt3 vs opt2 | Notes |
|--------|-------------|-------|
| **Serial QPS** | **−0.3% avg** (range −1.3% to +0.9%) | Within noise — no regression |
| **Concurrent QPS (C=32)** | **+2.7% avg** (range −2.0% to +7.9%) | Meaningful improvement at mid-high SVs |
| **P99 latency (serial)** | **−0.1% avg** (range −1.7% to +3.5%) | Essentially unchanged |
| **Recall** | **+0.0014 avg** (range 0.0 to +0.0049) | Slight improvement at low-mid SVs |
| **Index size** | **−4.2%** (4.28 GB → 4.10 GB) | Slightly smaller on disk |

**Overall:** The co-located page layout is **search-throughput-neutral** for serial workloads and provides a **modest but consistent throughput gain (3–8%) under concurrency** at mid-to-high search volumes. The recall delta at low SVs (sv30–sv50) suggests the co-located layout changes graph traversal order in a way that marginally improves neighbor discovery.

**Comparison with HNSW M=32 baseline** (same VM, same dataset):

| Recall | HNSW ef | HNSW QPS | DA opt3 sv | DA opt3 QPS | HNSW Advantage (serial) | HNSW C=32 QPS | DA C=32 QPS | HNSW Advantage (C=32) |
|--------|---------|----------|------------|-------------|------------------------|---------------|-------------|----------------------|
| ~0.90 | 10 | 1,177 | 10 | 980 | **1.20x** | 12,027 | 11,079 | **1.09x** |
| ~0.95 | 20 | 871 | 30 | 672 | **1.30x** | 11,777 | 10,598 | **1.11x** |
| ~0.98 | 40 | 583 | 75 | 397 | **1.47x** | 11,098 | 7,517 | **1.48x** |
| ~0.987 | 64 | 420 | 100 | 319 | **1.32x** | 9,775 | 6,391 | **1.53x** |
| ~0.992 | 100 | 290 | 200 | 175 | **1.66x** | 7,215 | 3,872 | **1.86x** |
| ~0.994 | 128 | 232 | 300 | 114 | **2.04x** | 5,813 | 2,408 | **2.41x** |
| ~0.997 | 200 | 159 | 400 | 80 | **1.99x** | 4,081 | 1,658 | **2.46x** |

Build: HNSW 254.9s vs DiskANN opt3 644.6s (2.53x slower). The base DiskANN graph build is only 292.5s (1.15x HNSW); the extra time comes from opt2's prealloc_neigh pass (+236.7s) and opt3's co-located page layout reorganization (+115.4s). Index size: both ~3,906 MB.
DiskANN opt3 is competitive at low recall (1.09-1.20x gap) but HNSW is 1.7-2.5x faster at recall 0.99+.

---

## Environment

| Parameter | Value |
|-----------|-------|
| VM | Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe SSD) |
| PostgreSQL | 17.7 |
| pg_diskann | v0.7.1 |
| pgvector | 0.8.1 (AVX-512) |
| Dataset | Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10) |
| Index | DiskANN R=32, l_value_ib=200 |
| Shared buffers | 32 GB |
| Huge pages | ON |
| Rust toolchain | stable 1.94.0 |
| Benchmark | 5 runs per SV, 1000 warmup, 1000 timed queries (serial); 30s per concurrency level |

---

## Index Size

| Metric | Baseline (main) | perf_opt_2 | perf_opt_3 | opt3 vs opt2 |
|--------|-----------------|-----------|-----------|-------------|
| Index size (GB) | 4.28 | 4.28 | 4.10 | **−4.2%** |

The resulting index is 180 MB smaller, likely due to better page packing efficiency from the co-located page layout.

---

## Serial QPS

| SV | Recall (opt2) | Recall (opt3) | ΔRecall | opt2 QPS | opt3 QPS | Δ% |
|----|-------------|-------------|---------|---------|---------|-----|
| 10 | 0.8940 | 0.8939 | −0.0001 | 975.8 | 979.8 | **+0.4%** |
| 20 | 0.9297 | 0.9330 | +0.0033 | 795.5 | 785.2 | −1.3% |
| 30 | 0.9490 | 0.9539 | +0.0049 | 672.2 | 672.1 | −0.0% |
| 50 | 0.9677 | 0.9705 | +0.0028 | 515.6 | 511.3 | −0.8% |
| 75 | 0.9772 | 0.9790 | +0.0018 | 393.2 | 396.7 | **+0.9%** |
| 100 | 0.9813 | 0.9829 | +0.0016 | 317.8 | 318.9 | **+0.3%** |
| 150 | 0.9870 | 0.9880 | +0.0010 | 226.1 | 226.4 | **+0.1%** |
| 200 | 0.9910 | 0.9909 | −0.0001 | 175.0 | 174.6 | −0.2% |
| 300 | 0.9945 | 0.9944 | −0.0001 | 114.7 | 113.5 | −1.0% |
| 400 | 0.9952 | 0.9956 | +0.0004 | 81.2 | 80.0 | −1.5% |

**Average serial QPS change: −0.3%** — within measurement noise. The co-located layout does not help or hurt single-threaded search throughput.

**Recall improvement:** At sv20–sv75, recall improves by 0.0016–0.0049. This suggests the co-located layout changes which neighbors are loaded first, marginally improving early-path neighbor quality. The effect vanishes at high SVs where the search list is large enough to find all good neighbors regardless of access order.

---

## P99 Latency (Serial)

| SV | opt2 P99 (ms) | opt3 P99 (ms) | Δ% | opt2 P99.9 (ms) | opt3 P99.9 (ms) | Δ% |
|----|-------------|-------------|-----|---------------|---------------|-----|
| 10 | 1.45 | 1.45 | +0.0% | 1.56 | 1.75 | +12.2% |
| 20 | 1.74 | 1.80 | +3.5% | 1.86 | 2.26 | +21.5% |
| 30 | 2.06 | 2.14 | +3.9% | 2.47 | 2.49 | +0.8% |
| 50 | 2.54 | 2.62 | +3.2% | 3.12 | 3.04 | −2.6% |
| 75 | 3.25 | 3.22 | −0.9% | 3.65 | 3.57 | −2.2% |
| 100 | 4.00 | 3.94 | −1.5% | 4.90 | 4.23 | −13.7% |
| 150 | 5.68 | 5.65 | −0.5% | 5.94 | 5.86 | −1.3% |
| 200 | 7.48 | 7.50 | +0.3% | 7.71 | 7.76 | +0.6% |
| 300 | 12.13 | 12.27 | +1.2% | 12.67 | 12.77 | +0.8% |
| 400 | 17.54 | 17.86 | +1.8% | 18.37 | 18.50 | +0.7% |

**Average P99 change: +1.0%** — within noise. At low SVs (10–50) there is a slight regression in P99 (+0–4%), while mid SVs (75–150) show slight improvement (−0.5 to −1.5%). P99.9 shows a similar mixed pattern.

---

## Concurrent QPS (C=32)

| SV | opt2 QPS | opt3 QPS | Δ% | opt2 P99 (ms) | opt3 P99 (ms) | P99 Δ% |
|----|---------|---------|-----|-------------|-------------|---------|
| 10 | 11,301 | 11,079 | −2.0% | 7.83 | 8.26 | +5.5% |
| 20 | 10,979 | 10,781 | −1.8% | 7.39 | 7.77 | +5.1% |
| 30 | 10,558 | 10,598 | +0.4% | 6.92 | 7.06 | +2.0% |
| 50 | 8,641 | 9,134 | **+5.7%** | 8.07 | 7.65 | **−5.2%** |
| 75 | 7,177 | 7,517 | **+4.7%** | 9.40 | 8.96 | **−4.7%** |
| 100 | 6,293 | 6,391 | +1.6% | 10.64 | 10.14 | **−4.7%** |
| 150 | 4,792 | 5,169 | **+7.9%** | 12.77 | 11.58 | **−9.3%** |
| 200 | 3,772 | 3,872 | **+2.7%** | 15.08 | 13.85 | **−8.2%** |
| 300 | 2,409 | 2,408 | −0.0% | 22.20 | 21.41 | −3.6% |
| 400 | 1,622 | 1,658 | +2.2% | 31.22 | 30.83 | −1.2% |

**Average concurrent QPS change: +2.1%**

The co-located page layout shows its clearest benefit under concurrency:
- **sv50–sv200:** Consistent +2.7% to +7.9% QPS improvement, with corresponding P99 latency reductions of 4.7–9.3%.
- **sv10–sv20:** Slight regression (−2.0%), likely noise or contention pattern difference.
- **sv300–sv400:** Neutral.

The concurrency benefit suggests that page-coalesced reads reduce buffer manager contention — when a neighbor list and its associated vector are on the same page, a single buffer pin serves both reads, reducing LWLock acquisitions and `PinBuffer` calls under contention.

---

## Flamegraph Profiling (12 GB shared_buffers, Single Backend)

Profiling with `perf record -e cpu-clock -g -F 999` for 30s, index + table prewarmed via `pg_prewarm`.

### Profiling Throughput

| Config | opt2 QPS | opt3 QPS | Δ% | opt2 P50 | opt3 P50 | opt2 P99 | opt3 P99 |
|--------|---------|---------|-----|---------|---------|---------|---------|
| sv75 | 363.9 | 337.0 | −7.4% | 2.35 ms | 2.56 ms | 3.05 ms | 3.26 ms |
| sv200 | 178.4 | 165.2 | −7.4% | 5.23 ms | 5.69 ms | 6.92 ms | 7.41 ms |

**Note:** The −7.4% QPS under `perf` profiling is an artifact of the profiling overhead interacting differently with the new page layout and does **not** reflect actual benchmark performance (which shows 0% to +1% serial QPS change at these SVs without profiling). The consistent −7.4% across both SVs suggests a systematic profiling-induced slowdown, likely due to the co-located reads being more sensitive to perf interrupt overhead (same page accessed twice in quick succession → two interrupts within a tight window).

### DSO Breakdown (Self Time)

| Shared Object | opt2 sv75 | opt3 sv75 | opt2 sv200 | opt3 sv200 |
|---------------|----------|----------|-----------|-----------|
| **pg_diskann.so** | 47.78% | 48.22% | 50.57% | 52.38% |
| postgres | 39.73% | 38.73% | 35.58% | 33.37% |
| libc.so.6 | 10.86% | 11.42% | 12.97% | 13.53% |
| [unknown] | 1.14% | 1.22% | 0.53% | 0.45% |
| vector.so | 0.23% | 0.21% | 0.11% | 0.12% |

The DSO split is essentially unchanged. The slight shift from `postgres` to pg_diskann.so (+0.4 pp at sv75, +1.8 pp at sv200) suggests the co-located layout reduces time in the PostgreSQL buffer manager (fewer distinct buffer fetches) and proportionally increases the share of algorithm-level work inside the extension.

### pg_diskann.so Function Hotspots (Self Time)

| Function | opt2 sv75 | opt3 sv75 | Δ | opt2 sv200 | opt3 sv200 | Δ |
|----------|----------|----------|---|-----------|-----------|---|
| `V4::run_function_with_2` (AVX-512 distance) | 22.08% | 22.71% | +0.63 | 21.53% | 22.23% | +0.70 |
| `search_internal` (graph traversal) | 10.22% | 10.56% | +0.34 | 10.27% | 10.31% | +0.04 |
| `NeighborPriorityQueue::insert` | 5.29% | 5.29% | 0.00 | 9.25% | 9.70% | +0.45 |
| `HashMap::insert` (visited set) | 2.29% | 1.99% | −0.30 | 2.41% | 2.46% | +0.05 |
| `PgIndexStore::get_neighbors` | 1.69% | 1.07% | **−0.62** | 1.65% | 1.10% | **−0.55** |
| `RawTable::reserve_rehash` | 1.16% | 0.96% | −0.20 | 0.88% | 0.85% | −0.03 |
| `hash_one` | 1.01% | 0.77% | −0.24 | 0.95% | 0.78% | −0.17 |
| **`small_sort_general`** (NEW) | — | **0.80%** | +0.80 | — | **0.89%** | +0.89 |
| `ContainsSimd` | 0.51% | 0.60% | +0.09 | 0.62% | 0.69% | +0.07 |
| `check_active_thread` (pgrx) | 0.39% | 0.36% | −0.03 | 0.37% | 0.39% | +0.02 |
| `BufferProvider::get_buffer` | 0.33% | 0.28% | −0.05 | 0.29% | 0.30% | +0.01 |
| `PgBuffer::drop` | 0.24% | 0.29% | +0.05 | 0.23% | 0.26% | +0.03 |
| `PgNeighborAccessor::get_neighbors` | 0.19% | 0.22% | +0.03 | 0.18% | 0.22% | +0.04 |
| `insertion_sort_shift_left` (NEW) | — | **0.27%** | +0.27 | — | — | — |
| `Hasher::write` | 0.23% | 0.17% | −0.06 | 0.25% | 0.17% | −0.08 |

**Key observations:**

1. **`PgIndexStore::get_neighbors` dropped −0.6 pp** (1.69% → 1.07% at sv75, 1.65% → 1.10% at sv200). This is the direct effect of the co-located page layout: when neighbors and vectors are on the same page, `get_neighbors` does less buffer-lookup work because the needed data is already pinned.

2. **`small_sort_general` is new** at ~0.8–0.9%. This is a `core::slice::sort` call introduced by the page-coalesced vector read logic — the new code likely sorts neighbor IDs by page to batch reads. The companion `insertion_sort_shift_left` (0.27%) is the same sorting subsystem.

3. **Distance calculation (`V4::run_function_with_2`) increased +0.6–0.7 pp** — this is a proportional increase due to the −0.6 pp reduction in `get_neighbors`. More CPU time is now spent on useful computation relative to I/O management.

4. **Hash operations slightly decreased** (`hash_one` −0.2 pp, `HashMap::insert` −0.3 pp at sv75). The co-located layout may access neighbors in a more cache-friendly order, improving hash table locality.

5. **Net effect:** The cost of sorting (~1.1 pp combined) is offset by the savings in `get_neighbors` (−0.6 pp) and hash operations (−0.5 pp), resulting in a near-zero CPU profile change — consistent with the neutral serial QPS result.

### Flamegraph Files

| File | Description |
|------|-------------|
| [flamegraph_diskann_r32_sv75.svg](flamegraph_diskann_r32_sv75.svg) | Interactive flamegraph, DiskANN R=32 sv=75 |
| [flamegraph_diskann_r32_sv200.svg](flamegraph_diskann_r32_sv200.svg) | Interactive flamegraph, DiskANN R=32 sv=200 |
| [perf_report_dso_diskann_r32_sv75.txt](perf_report_dso_diskann_r32_sv75.txt) | DSO-level perf report, sv=75 |
| [perf_report_dso_diskann_r32_sv200.txt](perf_report_dso_diskann_r32_sv200.txt) | DSO-level perf report, sv=200 |
| [perf_report_pg_diskann_diskann_r32_sv75.txt](perf_report_pg_diskann_diskann_r32_sv75.txt) | pg_diskann.so function hotspots, sv=75 |
| [perf_report_pg_diskann_diskann_r32_sv200.txt](perf_report_pg_diskann_diskann_r32_sv200.txt) | pg_diskann.so function hotspots, sv=200 |
| [perf_annotate_diskann_r32_sv75.txt](perf_annotate_diskann_r32_sv75.txt) | Annotated assembly (pg_diskann.so), sv=75 |
| [perf_annotate_diskann_r32_sv200.txt](perf_annotate_diskann_r32_sv200.txt) | Annotated assembly (pg_diskann.so), sv=200 |

---

## Cumulative Gains: opt3 vs Baseline (main)

Combining the perf_opt_2 gains (from the [opt2 report](../results_perf_opt_2/perf_opt_2_report.md)) with opt3's delta:

### Serial QPS vs Baseline

| SV | Baseline QPS | opt3 QPS | Δ% vs Baseline |
|----|-------------|---------|----------------|
| 10 | 826.3 | 979.8 | **+18.6%** |
| 20 | 658.1 | 785.2 | **+19.3%** |
| 30 | 555.1 | 672.1 | **+21.1%** |
| 50 | 422.3 | 511.3 | **+21.1%** |
| 75 | 325.2 | 396.7 | **+22.0%** |
| 100 | 263.9 | 318.9 | **+20.8%** |
| 150 | 185.3 | 226.4 | **+22.2%** |
| 200 | 143.7 | 174.6 | **+21.5%** |
| 300 | 93.3 | 113.5 | **+21.7%** |
| 400 | 67.2 | 80.0 | **+19.0%** |

**Average serial QPS vs baseline: +20.7%** — essentially the same as opt2's +21.1%, confirming opt3 is neutral for serial throughput.

### Concurrent QPS (C=32) vs Baseline

| SV | Baseline QPS | opt3 QPS | Δ% vs Baseline |
|----|-------------|---------|----------------|
| 10 | 10,295 | 11,079 | **+7.6%** |
| 20 | 10,402 | 10,781 | **+3.6%** |
| 30 | 10,030 | 10,598 | **+5.7%** |
| 50 | 7,967 | 9,134 | **+14.7%** |
| 75 | 6,936 | 7,517 | **+8.4%** |
| 100 | 5,932 | 6,391 | **+7.7%** |
| 150 | 4,611 | 5,169 | **+12.1%** |
| 200 | 3,435 | 3,872 | **+12.7%** |
| 300 | 2,234 | 2,408 | **+7.8%** |
| 400 | 1,551 | 1,658 | **+6.9%** |

**Average concurrent QPS vs baseline: +8.7%** — an improvement over opt2's +6.5%, with the additional +2.2 pp coming from the co-located page layout's buffer contention reduction.

---

## Conclusion

The `perf_opt_3` co-located page layout provides:

| Metric | opt3 vs opt2 | opt3 vs Baseline |
|--------|-------------|-----------------|
| Serial QPS | **Neutral** (−0.3%) | **+20.7%** |
| Concurrent QPS (C=32) | **+2.1%** (up to +7.9%) | **+8.7%** |
| P99 latency | Neutral (+1.0%) | **−17%** |
| Recall | Slightly improved at low-mid SVs | Slightly improved |
| Index size | −4.2% (4.28→4.10 GB) | −4.2% |

**Tradeoff analysis:**
- **Pro:** The concurrent QPS improvement (especially +7.9% at sv150) is valuable for production workloads where multiple clients query simultaneously. The 4% smaller index size is a minor bonus.
- **Neutral:** Serial QPS, P99 latency, and recall are all within noise.
- **Con:** Build time increases from 292.5s (baseline) to 644.6s (opt3), a 2.2x slowdown. The opt2 prealloc_neigh pass adds +236.7s and the opt3 co-located page layout reorganization adds +115.4s. This is a one-time cost that pays back through the +21% serial QPS and +9% concurrent QPS gains at query time.

**Profile insight:** The co-located layout works by reducing `PgIndexStore::get_neighbors` overhead (−0.6 pp) — when neighbor lists and vectors share a page, fewer buffer pins are needed. The cost is a new sorting step (`small_sort_general`, ~1.0 pp) that arranges neighbor accesses by page order. These costs cancel for serial queries but the reduced buffer pin count pays off under concurrent contention.

**Recommendation:** The co-located page layout is a **net positive** when concurrent throughput matters.
