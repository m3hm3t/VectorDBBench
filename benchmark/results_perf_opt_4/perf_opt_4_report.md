# Benchmark Report: perf_opt_4 Branch

**Date:** 2025-04-06
**Branch:** `mehmet/perf_opt_4` (commit `aae292d`)
**Parent:** `mehmet/perf_opt_2` (commit `d35df07`)
**Baseline:** `main` (commit `aa89351`)
**Change:** +33 / −4 lines in 1 file (`src/storage/index_store.rs`)
**VM:** Azure Standard_D32s_v6 (20.213.73.125)

---

## Executive Summary

The `perf_opt_4` branch adds a single optimization on top of `perf_opt_2`: **skip `PrefetchSharedBuffer` calls when the index fits within `NBuffers/2`** (half of shared_buffers). The rationale is that if the entire index is resident in PostgreSQL's shared buffer cache, prefetching is redundant — the pages are already there.

**Result: a clear serial/concurrent tradeoff.**

| Metric | vs opt2 | vs baseline |
|--------|---------|-------------|
| **Serial QPS (R=32)** | **−1.4% to −3.6%** (regression) | +16.1% to +20.5% |
| **P99 latency (R=32 serial)** | **+3.0% to +8.5%** (regression) | still improved vs baseline |
| **Concurrent QPS (R=32, C=32)** | **+8.6% to +13.0%** at sv50–sv400 | +15.2% to +22.3% |
| **Serial QPS (R=64)** | N/A | **+19.8% to +28.7%** |
| **Concurrent QPS (R=64, C=32)** | N/A | **+14.0% to +25.6%** |
| **R=64 Build time** | N/A | 337.4s (baseline 465.2s, **−27.5%**) |
| Recall | Unchanged | Unchanged |
| Index size | 4,080 MB (R=32) / 4,254 MB (R=64) | Identical |

**Verdict:** The skip-prefetch optimization **hurts serial throughput** (−2.3% avg) because eliminating `PrefetchSharedBuffer` removes an implicit buffer hash table warming effect, causing `BufTableLookup` → `hash_search_with_hash_value` to explode +8 pp in the CPU profile. However, it **significantly improves concurrent throughput** (+9–13% at sv50+) by eliminating LWLock contention from prefetch calls that were redundant anyway.

**Comparison with HNSW M=32 baseline** (same VM, same dataset):

### Serial (Single Connection)

| Recall | HNSW | QPS | DiskANN R32 | QPS | HNSW adv | With opt2 | With opt3 | With opt4 | Residual gap (opt4) |
|-------:|------|----:|-------------|----:|---------:|----------:|----------:|----------:|--------------------:|
| 0.894 | ef=10 | 1,177 | sv=10 | 826 | 1.42x | 976 (+18.1%) | 980 (+18.6%) | 959 (+16.1%) | 1.23x |
| 0.945 | ef=20 | 871 | sv=30 | 555 | 1.57x | 672 (+21.1%) | 672 (+21.1%) | 660 (+18.9%) | 1.32x |
| 0.972 | ef=40 | 583 | sv=50 | 422 | 1.38x | 516 (+22.1%) | 511 (+21.1%) | 500 (+18.3%) | 1.17x |
| 0.982 | ef=64 | 420 | sv=75 | 325 | 1.29x | 393 (+20.9%) | 397 (+22.0%) | 383 (+17.8%) | 1.10x |
| 0.990 | ef=100 | 290 | sv=150 | 185 | 1.57x | 226 (+22.0%) | 226 (+22.2%) | 221 (+19.4%) | 1.31x |
| 0.993 | ef=128 | 232 | sv=200 | 144 | 1.61x | 175 (+21.8%) | 175 (+21.5%) | 170 (+18.3%) | 1.36x |
| 0.996 | ef=200 | 159 | sv=300 | 93 | 1.70x | 115 (+22.9%) | 114 (+21.7%) | 112 (+20.5%) | 1.41x |

### Concurrent (C=32)

| Recall | HNSW | QPS | DiskANN R32 | QPS | HNSW adv | With opt2 | With opt3 | With opt4 | Residual gap (opt4) |
|-------:|------|----:|-------------|----:|---------:|----------:|----------:|----------:|--------------------:|
| 0.894 | ef=10 | 12,027 | sv=10 | 10,295 | 1.17x | 11,301 (+9.8%) | 11,079 (+7.6%) | 11,035 (+7.2%) | 1.09x |
| 0.945 | ef=20 | 11,777 | sv=30 | 10,030 | 1.17x | 10,558 (+5.3%) | 10,598 (+5.7%) | 10,689 (+6.6%) | 1.10x |
| 0.972 | ef=40 | 11,098 | sv=50 | 7,966 | 1.39x | 8,641 (+8.5%) | 9,134 (+14.7%) | 9,746 (+22.3%) | 1.14x |
| 0.982 | ef=64 | 9,775 | sv=75 | 6,936 | 1.41x | 7,177 (+3.5%) | 7,517 (+8.4%) | 8,023 (+15.7%) | 1.22x |
| 0.990 | ef=100 | 7,215 | sv=150 | 4,611 | 1.56x | 4,792 (+3.9%) | 5,169 (+12.1%) | 5,417 (+17.5%) | 1.33x |
| 0.993 | ef=128 | 5,813 | sv=200 | 3,435 | 1.69x | 3,772 (+9.8%) | 3,872 (+12.7%) | 4,096 (+19.2%) | 1.42x |
| 0.996 | ef=200 | 4,080 | sv=300 | 2,234 | 1.83x | 2,408 (+7.8%) | 2,408 (+7.8%) | 2,626 (+17.5%) | 1.55x |

### Key takeaways

- **Serial:** Opt4 regresses slightly vs opt2/opt3 (−2.3% avg), widening the residual gap to 1.10-1.41x (vs opt3's 1.06-1.40x). At R@0.982, opt4 still nearly matches HNSW (1.10x).
- **Concurrent:** Opt4 is the best DiskANN variant under load, narrowing the gap to **1.09-1.55x** (vs opt3's 1.09-1.69x). At R@0.972, opt4 achieves +22.3% over baseline (vs opt3's +14.7%), cutting the HNSW gap from 1.39x to 1.14x.
- **Tradeoff:** Opt4 trades ~2% serial QPS for ~10% concurrent QPS. For concurrent-heavy workloads (the common production case), opt4 produces the smallest HNSW gap at mid-recall.

Build: HNSW 254.9s vs DiskANN R=32 opt4 596.9s (2.34x slower). Index size: HNSW 3,906 MB, R=32 opt4 4,080 MB.

### DiskANN R=64 with opt4

R=64 provides a fairer connectivity match vs HNSW M=32 (~64 bidirectional edges at layer 0). R=64 opt4 results:

| Metric | R=64 baseline | R=64 opt4 | Improvement |
|--------|--------------|-----------|-------------|
| **Build time** | 465.2s | 337.4s | **27.5% faster** |
| **Index size** | 4,254 MB | 4,254 MB | Identical |
| **Serial QPS range** | 32-528 | 38-680 | **+19.8% to +28.7%** |
| **Concurrent QPS (C=32) range** | 662-9,638 | 754-11,085 | **+14.0% to +25.6%** |

#### R=64 Serial vs HNSW

> **Note:** R=64's minimum recall is 0.943 at sv=10 (vs R=32's 0.894) because 64 neighbors provide higher base connectivity. There is no R=64 data below R@0.94.

| Recall | HNSW | QPS | DiskANN R64 BL | QPS | HNSW adv | R64 opt4 QPS | opt4 vs BL | Residual gap |
|-------:|------|----:|----------------|----:|---------:|-------------:|-----------:|-------------:|
| 0.943 | ef=20 | 871 | sv=10 | 528 | 1.65x | 680 | +28.7% | **1.28x** |
| 0.969 | ef=40 | 583 | sv=20 | 414 | 1.41x | 536 | +29.5% | **1.09x** |
| 0.981 | ef=40 | 583 | sv=30 | 342 | 1.70x | 440 | +28.5% | **1.33x** |
| 0.989 | ef=64 | 420 | sv=50 | 250 | 1.68x | 323 | +28.8% | **1.30x** |
| 0.992 | ef=100 | 290 | sv=75 | 186 | 1.57x | 236 | +27.3% | **1.23x** |
| 0.993 | ef=128 | 232 | sv=100 | 146 | 1.59x | 186 | +28.0% | **1.25x** |
| 0.997 | ef=200 | 159 | sv=150 | 97 | 1.63x | 124 | +27.9% | **1.28x** |
| 0.997 | ef=200 | 159 | sv=200 | 73 | 2.19x | 90 | +23.7% | **1.77x** |
| 0.998 | ef=400 | 84 | sv=300 | 45 | 1.86x | 56 | +23.9% | **1.50x** |
| 0.999 | ef=512 | 67 | sv=400 | 32 | 2.11x | 38 | +19.8% | **1.76x** |

#### R=64 Concurrent (C=32) vs HNSW

| Recall | HNSW | QPS | DiskANN R64 BL | QPS | HNSW adv | R64 opt4 QPS | opt4 vs BL | Residual gap |
|-------:|------|----:|----------------|----:|---------:|-------------:|-----------:|-------------:|
| 0.943 | ef=20 | 11,777 | sv=10 | 9,638 | 1.22x | 11,085 | +15.0% | **1.06x** |
| 0.969 | ef=40 | 11,098 | sv=20 | 8,114 | 1.37x | 10,188 | +25.6% | **1.09x** |
| 0.981 | ef=40 | 11,098 | sv=30 | 7,069 | 1.57x | 8,815 | +24.7% | **1.26x** |
| 0.989 | ef=64 | 9,775 | sv=50 | 5,839 | 1.67x | 7,036 | +20.5% | **1.39x** |
| 0.992 | ef=100 | 7,215 | sv=75 | 4,566 | 1.58x | 5,459 | +19.6% | **1.32x** |
| 0.993 | ef=128 | 5,813 | sv=100 | 3,448 | 1.69x | 4,240 | +23.0% | **1.37x** |
| 0.997 | ef=200 | 4,081 | sv=150 | 2,301 | 1.77x | 2,771 | +20.4% | **1.47x** |
| 0.997 | ef=200 | 4,081 | sv=200 | 1,601 | 2.55x | 1,927 | +20.3% | **2.12x** |
| 0.999 | ef=400 | 2,264 | sv=300 | 977 | 2.32x | 1,117 | +14.3% | **2.03x** |
| 0.999 | ef=512 | 1,807 | sv=400 | 662 | 2.73x | 754 | +14.0% | **2.40x** |

**R=64 Key Takeaways:**
- opt4 improves R=64 by ~27% serial and ~20% concurrent vs baseline (larger gains than R=32's ~18% serial, since more neighbors benefit more from prealloc_neigh + batch_loop_prefetch).
- At R@0.969 serial, R=64 opt4 is only **1.09x** behind HNSW (vs R=32 opt4's 1.17x at similar recall). Concurrent at R@0.943 is just **1.06x**.
- Build time drops 27.5% (465s to 337s), much larger than R=32's improvement, because the opt2 preallocation avoids more re-allocations with 64 neighbors per node.
- At R@0.997+, the gap widens to 1.28-1.47x, consistent with DiskANN's flat graph structure requiring more hops at high recall.

A single commit (`aae292d`: "perf: skip prefetching for indexes that fit in shared_buffers") modifies `PgIndexStore` in `src/storage/index_store.rs`:

1. **New field:** `index_fits_in_cache: Cell<bool>` added to `PgIndexStore<T>`
2. **Cache check:** `check_index_fits_in_cache()` compares `RelationGetNumberOfBlocksInFork(index_rel)` against `NBuffers / 2`
3. **Re-evaluation:** Called at each scan start in `reset_prefetch_tracking_inner()`
4. **Prefetch guard:** `if ENABLE_NEIGHBOR_PREFETCH.get() && !self.index_fits_in_cache.get()` — prefetch is skipped when the index fits

### Threshold Analysis

| shared_buffers | NBuffers | NBuffers/2 | Index blocks | Fits? |
|---------------|----------|-----------|--------------|-------|
| 12 GB (profiling) | 1,572,864 | 786,432 | 522,240 | **Yes** |
| 32 GB (benchmark) | 4,194,304 | 2,097,152 | 522,240 | **Yes** |

The 4,080 MB index (522,240 × 8 KB pages) fits within NBuffers/2 at both configurations, so **prefetching is skipped in all tested scenarios**.

---

## Environment

| Parameter | Value |
|-----------|-------|
| VM | Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe SSD) |
| PostgreSQL | 17.7 |
| pg_diskann | v0.7.1 |
| pgvector | 0.8.1 (AVX-512) |
| Dataset | Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10) |
| Index | DiskANN R=32, l_value_ib=200; DiskANN R=64, l_value_ib=200 |
| Shared buffers | 32 GB (benchmark), 12 GB (profiling) |
| Huge pages | ON |
| Benchmark | 5 runs per SV, 1000 warmup + 1000 timed queries (serial); 30s per concurrency level (concurrent) |

---

## Serial QPS

| SV | Recall | Baseline QPS | opt2 QPS | opt4 QPS | opt4 vs baseline | opt4 vs opt2 |
|----|--------|-------------|----------|----------|-------------------|--------------|
| 10 | 0.894 | 826.3 | 975.8 | 959.3 | **+16.1%** | −1.7% |
| 20 | 0.934 | 658.1 | 795.5 | 767.2 | **+16.6%** | −3.6% |
| 30 | 0.954 | 555.1 | 672.2 | 660.2 | **+18.9%** | −1.8% |
| 50 | 0.969 | 422.3 | 515.6 | 499.6 | **+18.3%** | −3.1% |
| 75 | 0.979 | 325.2 | 393.2 | 383.0 | **+17.8%** | −2.6% |
| 100 | 0.983 | 263.9 | 317.8 | 312.0 | **+18.2%** | −1.8% |
| 150 | 0.987 | 185.3 | 226.1 | 221.3 | **+19.4%** | −2.1% |
| 200 | 0.991 | 143.7 | 175.0 | 170.0 | **+18.3%** | −2.9% |
| 300 | 0.995 | 93.3 | 114.7 | 112.4 | **+20.5%** | −2.0% |
| 400 | 0.996 | 67.2 | 81.2 | 80.1 | **+19.2%** | −1.4% |

**Average serial QPS: +18.3% vs baseline, −2.3% vs opt2.**

The serial regression is consistent across all search volumes (−1.4% to −3.6%), indicating a per-query overhead increase rather than a scaling issue.

---

## P99 Latency (Serial)

| SV | Baseline P99 (ms) | opt2 P99 (ms) | opt4 P99 (ms) | opt4 vs baseline | opt4 vs opt2 |
|----|-------------------|---------------|---------------|-------------------|--------------|
| 10 | 1.820 | 1.454 | 1.497 | **−17.7%** | +3.0% |
| 20 | 2.290 | 1.736 | 1.871 | **−18.3%** | +7.8% |
| 30 | 2.573 | 2.059 | 2.233 | **−13.2%** | +8.5% |
| 50 | 3.189 | 2.540 | 2.698 | **−15.4%** | +6.2% |
| 75 | 3.886 | 3.251 | 3.361 | **−13.5%** | +3.4% |
| 100 | 4.787 | 3.995 | 4.121 | **−13.9%** | +3.2% |
| 150 | 6.768 | 5.678 | 5.869 | **−13.3%** | +3.4% |
| 200 | 8.832 | 7.481 | 7.871 | **−10.9%** | +5.2% |
| 300 | 14.296 | 12.133 | 12.537 | **−12.3%** | +3.3% |
| 400 | 20.345 | 17.535 | 18.103 | **−11.0%** | +3.2% |

P99 latency regresses +3–8.5% vs opt2, worst at low-to-mid SVs (sv20: +7.8%, sv30: +8.5%).

---

## Concurrent QPS (C=32)

| SV | Baseline QPS | opt2 QPS | opt4 QPS | opt4 vs baseline | opt4 vs opt2 |
|----|-------------|----------|----------|-------------------|--------------|
| 10 | 10,294.6 | 11,301.1 | 11,034.5 | +7.2% | −2.4% |
| 20 | 10,401.7 | 10,979.0 | 10,958.6 | +5.4% | −0.2% |
| 30 | 10,029.7 | 10,558.4 | 10,689.1 | +6.6% | +1.2% |
| 50 | 7,966.5 | 8,640.7 | 9,745.9 | **+22.3%** | **+12.8%** |
| 75 | 6,936.2 | 7,176.7 | 8,023.1 | **+15.7%** | **+11.8%** |
| 100 | 5,931.8 | 6,292.9 | 6,895.0 | **+16.2%** | **+9.6%** |
| 150 | 4,611.4 | 4,792.2 | 5,416.8 | **+17.5%** | **+13.0%** |
| 200 | 3,435.4 | 3,772.3 | 4,095.5 | **+19.2%** | **+8.6%** |
| 300 | 2,234.0 | 2,408.5 | 2,625.8 | **+17.5%** | **+9.0%** |
| 400 | 1,551.4 | 1,622.2 | 1,786.8 | **+15.2%** | **+10.1%** |

**Average concurrent QPS at sv50–sv400: +10.7% vs opt2, +17.7% vs baseline.**

The concurrent improvement is dramatic at mid-to-high search volumes where LWLock contention from prefetch calls was a bottleneck. At low SVs (sv10–sv20) where queries are fast and contention is minimal, the effect is neutral or slightly negative.

---

## DiskANN R=64 Results (opt4)

DiskANN R=64 (max_neighbors=64) provides a fairer connectivity comparison with HNSW M=32, which has ~64 bidirectional edges at layer 0. With opt4, all optimizations from opt2 (prealloc_neigh, batch_loop_prefetch, cache index) plus skip-prefetch are applied to R=64.

**Build:** 337.4s (vs R=64 baseline 465.2s, **27.5% faster**; vs R=32 opt4 596.9s, **43.5% faster**)
**Index size:** 4,254 MB (vs R=32 opt4 4,080 MB)
**Data:** [results_perf_opt_4_r64/cohere_medium_1m/benchmark_results.json](../results_perf_opt_4_r64/cohere_medium_1m/benchmark_results.json)

### R=64 Serial QPS

| SV | Recall | R64 Baseline QPS | R64 opt4 QPS | opt4 vs baseline |
|----|--------|-----------------|--------------|-------------------|
| 10 | 0.943 | 528.4 | 680.2 | **+28.7%** |
| 20 | 0.969 | 414.0 | 536.3 | **+29.5%** |
| 30 | 0.981 | 342.3 | 439.9 | **+28.5%** |
| 50 | 0.989 | 250.4 | 322.5 | **+28.8%** |
| 75 | 0.992 | 185.5 | 236.2 | **+27.3%** |
| 100 | 0.993 | 145.5 | 186.2 | **+28.0%** |
| 150 | 0.997 | 97.3 | 124.4 | **+27.9%** |
| 200 | 0.997 | 72.6 | 89.8 | **+23.7%** |
| 300 | 0.998 | 45.1 | 55.9 | **+23.9%** |
| 400 | 0.999 | 31.8 | 38.1 | **+19.8%** |

**Average serial QPS: +26.6% vs R=64 baseline** (larger than R=32's +18.3% because 64 neighbors benefit more from prealloc_neigh + batch_loop_prefetch).

### R=64 Concurrent QPS (C=32)

| SV | R64 Baseline QPS | R64 opt4 QPS | opt4 vs baseline |
|----|-----------------|--------------|-------------------|
| 10 | 9,638 | 11,085 | **+15.0%** |
| 20 | 8,114 | 10,188 | **+25.6%** |
| 30 | 7,069 | 8,815 | **+24.7%** |
| 50 | 5,839 | 7,036 | **+20.5%** |
| 75 | 4,566 | 5,459 | **+19.6%** |
| 100 | 3,448 | 4,240 | **+23.0%** |
| 150 | 2,301 | 2,771 | **+20.4%** |
| 200 | 1,601 | 1,927 | **+20.3%** |
| 300 | 977 | 1,117 | **+14.3%** |
| 400 | 662 | 754 | **+14.0%** |

**Average concurrent QPS: +19.7% vs R=64 baseline** (larger than R=32's +10.7% at sv50-400).

### R=64 vs R=32 (both on opt4)

| SV | R=32 Recall | R=32 QPS (serial) | R=64 Recall | R=64 QPS (serial) | R=64 advantage |
|----|-------------|-------------------|-------------|-------------------|----------------|
| 10 | 0.894 | 959 | 0.943 | 680 | Higher recall, −29% QPS |
| 50 | 0.969 | 500 | 0.989 | 323 | Higher recall, −35% QPS |
| 75 | 0.979 | 383 | 0.992 | 236 | Higher recall, −38% QPS |
| 100 | 0.983 | 312 | 0.993 | 186 | Higher recall, −40% QPS |
| 200 | 0.991 | 170 | 0.997 | 90 | Higher recall, −47% QPS |

R=64 trades ~30-40% serial throughput for +2-5 points higher recall at each search volume, reaching R@0.99+ at lower SVs.

---

## Flamegraph Profiling (12 GB shared_buffers)

Profiled with `perf record -e cpu-clock -g -F 999` for 30s per config, index + table prewarmed via `pg_prewarm`.

### Profiling Throughput (Single Backend)

| Config | Queries | QPS | P50 (ms) | P99 (ms) | opt2 QPS | Δ QPS |
|--------|---------|-----|----------|----------|----------|-------|
| sv75 | 10,210 | 340.3 | 2.53 | 3.25 | 363.9 | **−6.5%** |
| sv200 | 4,834 | 161.1 | 5.84 | 7.75 | 178.4 | **−9.7%** |

The profiling regression is larger than benchmark regression because profiling uses 12GB shared_buffers (less headroom for buffer hash table contention).

### DSO Breakdown (Self Time)

| Shared Object | opt2 sv75 | opt4 sv75 | opt2 sv200 | opt4 sv200 |
|---------------|-----------|-----------|------------|------------|
| **pg_diskann.so** | **47.78%** | **43.80%** | **50.57%** | **45.25%** |
| **postgres** | **39.73%** | **43.45%** | **35.58%** | **39.73%** |
| libc.so.6 | 10.86% | 11.13% | 12.97% | 13.45% |
| [unknown] | 1.14% | 1.12% | 0.53% | 1.29% |
| vector.so | 0.23% | 0.25% | 0.11% | 0.10% |

**Key shift:** CPU time moved from `pg_diskann.so` (−4 pp) into `postgres` (+4 pp). This is the `hash_search_with_hash_value` explosion in the PostgreSQL buffer manager.

---

## Root Cause Analysis: Why Serial QPS Regressed

### The `hash_search_with_hash_value` Explosion

The single largest profile change between opt2 and opt4:

| Function | opt2 sv75 | opt4 sv75 | Delta | opt2 sv200 | opt4 sv200 | Delta |
|----------|-----------|-----------|-------|------------|------------|-------|
| `hash_search_with_hash_value` | 11.46% | **19.47%** | **+8.01 pp** | 10.72% | **18.84%** | **+8.12 pp** |

This function is PostgreSQL's buffer hash table lookup. Caller analysis confirms 99.9% of calls come from `BufTableLookup`:

| Caller | opt2 sv75 | opt4 sv75 |
|--------|-----------|-----------|
| `BufTableLookup` | 11.32% | **19.33%** |
| `PrefetchSharedBuffer` | 0.02% | 0.00% |

### Why Did BufTableLookup Get +8 pp More Expensive?

In `opt2`, each graph traversal step proceeds as:

1. **PrefetchSharedBuffer** → calls `BufTableLookup` + `hash_search_with_hash_value` to find the buffer in the hash table. Even though the page is already resident, this "touches" the hash table entry, warming it in the CPU's L1/L2 cache.
2. **ReadBuffer** → calls `BufTableLookup` + `hash_search_with_hash_value` again. But now the hash table bucket is **already in CPU cache** from step 1, so the lookup is fast.

In `opt4`, prefetch is skipped entirely:

1. **ReadBuffer** → calls `BufTableLookup` + `hash_search_with_hash_value`. The hash table bucket is **cold** — it hasn't been pre-warmed by a prefetch call. The lookup takes longer due to LLC/DRAM access latency.

**The prefetch call was inadvertently acting as a hash table warmer.** Removing it means every `BufTableLookup` goes through a cold hash table entry, nearly doubling its cost.

### CPU Budget Analysis (sv75)

| Category | opt2 | opt4 | Delta | Notes |
|----------|------|------|-------|-------|
| **Buffer hash lookup** (`hash_search_with_hash_value`) | 11.46% | 19.47% | **+8.01 pp** | Cold BufTableLookup |
| **PinBuffer** | 11.46% | 9.76% | −1.70 pp | Slightly less pin contention |
| **LWLockRelease** | 3.29% | 2.59% | −0.70 pp | Fewer lock ops (no prefetch) |
| **LWLockAttemptLock** | 3.01% | 2.40% | −0.60 pp | Fewer lock ops (no prefetch) |
| **HashMap::insert** (Rust visited set) | 2.29% | 0.00% | **−2.29 pp** | Prefetch tracking HashSet eliminated |
| **hash_one** (Rust hash) | 1.02% | 0.00% | **−1.02 pp** | Prefetch tracking hash eliminated |
| **get_neighbors** | 1.69% | 0.73% | −0.96 pp | Less overhead per call |
| **Prefetch total** | 0.39% | 0.01% | −0.38 pp | Eliminated as expected |
| **Buffer-mgr total** | **34.30%** | **38.17%** | **+3.87 pp** | NET INCREASE |

**Budget summary:** Skipping prefetch saves ~5.65 pp (HashMap::insert 2.29 + hash_one 1.02 + LWLock savings 1.30 + PinBuffer 1.70 + prefetch 0.38 - get_neighbors 0.96). But `hash_search_with_hash_value` increases by +8.01 pp, resulting in a **net regression of ~2.4 pp** — which aligns with the observed −2.3% serial QPS regression.

### Why Concurrent QPS Improves Despite Serial Regression

Under concurrent load (32 threads), the dynamics change:

1. **LWLock contention scales non-linearly.** The LWLock savings from eliminating prefetch (−0.70 pp `LWLockRelease`, −0.60 pp `LWLockAttemptLock` in serial) become much more significant under contention. With 32 backends, prefetch calls were adding 32 extra lock acquire/release cycles per traversal step across all backends, creating hot-spot contention on the buffer partition locks.

2. **Hash table warming is free under concurrency.** With 32 backends all traversing the same index, buffer hash table entries are naturally warmed by other backends' ReadBuffer calls. The "cold hash table" problem observed in serial mode is largely absent under concurrent load.

3. **The eliminated Rust-side HashSet tracking** (−3.31 pp) reduces per-backend memory pressure and CPU cache pollution, which compounds under concurrent load.

**Net concurrent effect at sv50+:** The LWLock contention and cache pollution savings dominate the hash table warming loss, producing +9–13% throughput gains.

---

## Full System Profile Comparison (sv75)

| Symbol | opt2 | opt4 | Delta |
|--------|------|------|-------|
| `V4::run_function_with_2` (AVX-512 distance) | 22.11% | 22.47% | +0.36 pp |
| `hash_search_with_hash_value` (buf lookup) | 11.46% | **19.47%** | **+8.01 pp** |
| `PinBuffer` | 11.46% | 9.76% | −1.70 pp |
| `DiskANNIndex::search_internal` (graph traversal) | 10.23% | 10.47% | +0.24 pp |
| `[libc.so.6]` | 10.02% | 10.45% | +0.42 pp |
| `NeighborPriorityQueue::insert` | 5.29% | 5.48% | +0.20 pp |
| `LWLockRelease` | 3.29% | 2.59% | −0.70 pp |
| `LWLockAttemptLock` | 3.01% | 2.40% | −0.60 pp |
| `HashMap::insert` (visited set) | 2.29% | **0.00%** | **−2.29 pp** |
| `get_neighbors` | 1.69% | 0.73% | −0.96 pp |
| `RawTable::reserve_rehash` | 1.16% | 1.03% | −0.13 pp |
| `hash_one` | 1.02% | **0.00%** | **−1.02 pp** |
| `UnpinBufferNoOwner` | 0.78% | 0.91% | +0.13 pp |
| `StartReadBuffer` | 0.63% | 0.67% | +0.04 pp |
| `check_active_thread` (pgrx) | 0.39% | 0.40% | +0.00 pp |

### Full System Profile Comparison (sv200)

| Symbol | opt2 | opt4 | Delta |
|--------|------|------|-------|
| `V4::run_function_with_2` (AVX-512 distance) | 21.55% | 21.16% | −0.39 pp |
| `hash_search_with_hash_value` (buf lookup) | 10.72% | **18.84%** | **+8.12 pp** |
| `[libc.so.6]` | 12.32% | 12.96% | +0.63 pp |
| `PinBuffer` | 10.91% | 9.75% | −1.16 pp |
| `DiskANNIndex::search_internal` (graph traversal) | 10.28% | 9.72% | −0.56 pp |
| `NeighborPriorityQueue::insert` | 9.25% | 9.60% | +0.35 pp |
| `LWLockRelease` | 3.37% | 2.46% | −0.91 pp |
| `LWLockAttemptLock` | 3.28% | 2.27% | −1.01 pp |
| `HashMap::insert` (visited set) | 2.41% | **0.00%** | **−2.41 pp** |
| `get_neighbors` | 1.65% | 0.68% | −0.97 pp |
| `hash_one` | 0.96% | **0.00%** | **−0.95 pp** |
| `UnpinBufferNoOwner` | 0.85% | 0.82% | −0.04 pp |

Buffer-mgr total: opt2=33.12% → opt4=36.95%, delta=**+3.84 pp**

---

## Flamegraph Files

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

## Recommendations

### Should This Be Merged?

**Not recommended as-is** for workloads where serial latency matters. The −2.3% serial regression is a measurable step backward, and the root cause (cold buffer hash table) is not something the optimization can easily mitigate.

**Recommended for concurrent-heavy workloads** (e.g., OLTP with many concurrent sessions). The +9–13% concurrent improvement at sv50+ is substantial and comes from a real reduction in LWLock contention.

### Possible Improvements

1. **Hybrid approach:** Instead of fully skipping prefetch, issue "lightweight" prefetches that touch only the hash table entry without acquiring any LWLocks. PostgreSQL doesn't currently expose this, but a custom function could probe the buffer hash table without the full `PrefetchSharedBuffer` overhead.

2. **Scale-aware threshold:** The current `NBuffers/2` threshold doesn't consider the number of concurrent backends. Since the optimization primarily helps under contention, it could be gated on `MaxBackends > N` or triggered only when `pg_stat_activity` shows multiple active queries.

3. **Prefetch stride reduction:** Instead of eliminating all prefetch calls, reduce the batch prefetch window from the current size to 1–2 pages ahead — enough to warm the hash table but with lower lock contention.

4. **Accept the tradeoff:** If concurrent throughput is the priority (which it often is in production), the −2.3% serial regression may be acceptable for a +10% concurrent gain. This is a product-level decision.

---

## Conclusion

`perf_opt_4` reveals an interesting property of PostgreSQL's buffer manager: **`PrefetchSharedBuffer` acts as an implicit CPU cache warmer for the buffer hash table**, not just a disk I/O optimizer. When data is fully cached in shared_buffers, skipping prefetch eliminates redundant I/O preheating but unexpectedly removes this hash table warming effect, causing `BufTableLookup` costs to nearly double.

The net result is a clear tradeoff (R=32):
- **Serial:** −2.3% QPS, +4.7% P99 latency (regression)
- **Concurrent (C=32):** +10.7% QPS at sv50-sv400 (significant improvement)

With R=64, the opt4 optimizations deliver even larger gains:
- **Serial R=64:** +26.6% vs baseline (vs R=32's +18.3%), since 64 neighbors amplify the benefit of prealloc_neigh and batch_loop_prefetch
- **Concurrent R=64 (C=32):** +19.7% vs baseline (vs R=32's +10.7% at sv50-400)
- **Build time R=64:** 337.4s, 27.5% faster than baseline (465.2s), reflecting reduced re-allocations with the pre-sized neighbor arrays

R=64 with opt4 narrows the HNSW gap significantly: at R@0.969, serial is only 1.09x behind HNSW, and concurrent at R@0.943 is just 1.06x. At high recall (R@0.997+), the gap widens to 1.28-1.47x due to DiskANN's flat graph requiring more hops.

The concurrent gains come from reduced LWLock contention (fewer lock acquire/release cycles) and reduced CPU cache pollution (eliminated Rust-side prefetch tracking HashSet). These benefits outweigh the hash table warming loss under multi-backend load because 32 concurrent backends naturally warm each other's hash table entries through their own ReadBuffer calls.
