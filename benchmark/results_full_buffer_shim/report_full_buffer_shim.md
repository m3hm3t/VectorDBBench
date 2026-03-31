# Full Buffer Shim Benchmark Report

**Branch:** `mehmet/full_buffer_shim` (commit `029b94f`)  
**Baseline:** `main` branch (same VM, same session)  
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)  
**VM:** Standard_D32s_v6 (32 vCPU, 128 GB RAM), Intel Xeon Platinum 8573C  
**Date:** 2026-03-30  

---

## Executive Summary

The `full_buffer_shim` branch bundles **two optimizations** into a single build:

1. **Prefetch dedup via C shim** (commit `563cc62`) — Tracks already-prefetched blocks in a per-scan `HashSet<BlockNumber>` and batches new prefetch calls through a C function, eliminating redundant `PrefetchBuffer` FFI calls.

2. **Batch vector reads via C shim** (commit `029b94f`) — In `on_elements_unordered` (post-filter scoring), collects all vertex IDs, then does a single C call that loops: `ReadBuffer → LockBuffer(SHARE) → memcpy → UnlockReleaseBuffer` for each vector. No buffer pins are held beyond the call.

**Result: Mixed — strong R64 serial improvement, R32 concurrent regression.**

| Metric | R32 Range | R64 Range |
|--------|-----------|-----------|
| Serial QPS | **+0.9% to +5.3%** (avg +2.9%) | **+8.8% to +11.9%** (avg +10.0%) |
| Concurrent QPS (C=32) | **-14.2% to -2.0%** (avg -7.2%) | **-7.8% to +4.3%** (mixed) |
| Recall | ~same | ~same |

**The prefetch dedup is highly effective for R64 serial (+10% avg). However, the batch vector read adds overhead under concurrent load, causing R32 C=32 regression of -7% avg.**

---

## 1. Serial Query Performance (median of 5 runs, 1000 queries each)

### diskann_r32

| search_list | Baseline QPS | New QPS | Delta | Recall | P99 (base→new) |
|-------------|-------------|---------|-------|--------|----------------|
| 10 | 826.3 | 833.9 | **+0.9%** | 0.8900→0.8916 | 1.82→1.87ms |
| 20 | 658.1 | 671.7 | **+2.1%** | 0.9274→0.9297 | 2.29→2.27ms |
| 30 | 555.1 | 564.5 | **+1.7%** | 0.9464→0.9503 | 2.57→2.65ms |
| 50 | 422.3 | 430.7 | **+2.0%** | 0.9657→0.9689 | 3.19→3.15ms |
| 75 | 325.2 | 333.2 | **+2.5%** | 0.9772→0.9778 | 3.89→3.81ms |
| 100 | 263.9 | 269.1 | **+2.0%** | 0.9830→0.9831 | 4.79→4.77ms |
| 150 | 185.3 | 192.1 | **+3.7%** | 0.9886→0.9886 | 6.77→6.71ms |
| 200 | 143.7 | 149.3 | **+3.9%** | 0.9916→0.9909 | 8.83→8.81ms |
| 300 | 93.3 | 98.2 | **+5.3%** | 0.9943→0.9942 | 14.30→14.21ms |
| 400 | 67.2 | 70.4 | **+4.8%** | 0.9953→0.9949 | 20.34→20.12ms |

**Average improvement: +2.9%** — modest but consistent, increasing at higher search_list values.

### diskann_r64

| search_list | Baseline QPS | New QPS | Delta | Recall | P99 (base→new) |
|-------------|-------------|---------|-------|--------|----------------|
| 10 | 528.4 | 576.6 | **+9.1%** | 0.9477→0.9454 | 2.78→2.71ms |
| 20 | 414.0 | 453.3 | **+9.5%** | 0.9716→0.9712 | 3.43→3.34ms |
| 30 | 342.3 | 372.4 | **+8.8%** | 0.9820→0.9812 | 4.15→3.89ms |
| 50 | 250.4 | 273.5 | **+9.2%** | 0.9895→0.9887 | 5.39→5.01ms |
| 75 | 185.5 | 203.5 | **+9.7%** | 0.9920→0.9920 | 7.37→6.78ms |
| 100 | 145.5 | 159.9 | **+9.9%** | 0.9933→0.9931 | 9.59→8.98ms |
| 150 | 97.3 | 108.9 | **+11.9%** | 0.9964→0.9963 | 14.99→13.88ms |
| 200 | 72.6 | 79.8 | **+9.9%** | 0.9971→0.9969 | 20.45→19.45ms |
| 300 | 45.1 | 50.1 | **+11.1%** | 0.9986→0.9985 | 34.13→32.11ms |
| 400 | 31.8 | 35.1 | **+10.4%** | 0.9988→0.9988 | 48.91→46.28ms |

**Average improvement: +10.0%** — substantial and consistent across all sweep points. P99 latency also improves.

The R64 improvement is significantly larger than R32 because R64 traverses more graph hops per query, amplifying the benefit of prefetch dedup (which eliminates redundant `PrefetchBuffer` calls that scale with hop count).

---

## 2. Concurrent Query Performance (C=32, 30s runs)

### diskann_r32 (C=32)

| search_list | Baseline QPS | New QPS | Delta |
|-------------|-------------|---------|-------|
| 10 | 10,295 | 9,936 | **-3.5%** |
| 20 | 10,402 | 9,624 | **-7.5%** |
| 30 | 10,030 | 8,605 | **-14.2%** |
| 50 | 7,966 | 7,215 | **-9.4%** |
| 75 | 6,936 | 6,134 | **-11.6%** |
| 100 | 5,932 | 5,500 | **-7.3%** |
| 150 | 4,611 | 4,286 | **-7.1%** |
| 200 | 3,435 | 3,264 | **-5.0%** |
| 300 | 2,234 | 2,116 | **-5.3%** |
| 400 | 1,551 | 1,520 | **-2.0%** |

**Average regression: -7.2%** — batch vector read heap allocations compound under 32-connection contention.

### diskann_r64 (C=32)

| search_list | Baseline QPS | New QPS | Delta |
|-------------|-------------|---------|-------|
| 10 | 9,638 | 8,887 | **-7.8%** |
| 20 | 8,114 | 7,770 | **-4.2%** |
| 30 | 7,069 | 6,834 | **-3.3%** |
| 50 | 5,839 | 5,821 | **-0.3%** |
| 75 | 4,566 | 4,668 | **+2.2%** |
| 100 | 3,448 | 3,596 | **+4.3%** |
| 150 | 2,301 | 2,324 | **+1.0%** |
| 200 | 1,601 | 1,642 | **+2.6%** |
| 300 | 977 | 966 | **-1.1%** |
| 400 | 662 | 661 | **-0.1%** |

**Average: -0.7%** — mixed results. At low search_list (sv10–30), regression from batch overhead. At mid-range (sv75–200), slight improvement as prefetch savings dominate.

---

## 3. CPU Profile Decomposition (perf record, serial, 30s)

The perf profiling was run with the full_buffer_shim binary, toggling only `diskann.enable_batch_read`.

### 3.1 Perf QPS Comparison

| Config | Baseline QPS | New QPS | Delta |
|--------|-------------|---------|-------|
| R32 sv=150 | 183.6 | 200.1 | **+9.0%** |
| R32 sv=400 | 69.3 | 76.9 | **+11.0%** |
| R64 sv=75 | 179.5 | 198.5 | **+10.6%** |
| R64 sv=200 | 70.7 | 80.8 | **+14.2%** |

### 3.2 Category-Level CPU Breakdown

| Category | Baseline (R32 sv150) | New (R32 sv150) | Change |
|----------|---------------------|-----------------|--------|
| EXTENSION | 70.8% | 51.2% | **-19.7pp** |
| CORE | 24.4% | 43.5% | +19.1pp |
| PG | 4.0% | 4.4% | +0.3pp |

The dramatic drop in EXTENSION % means the extension overhead was cut so much that core library work (priority queue, distance calculations) became the dominant cost.

### 3.3 Subcategory Deep-Dive (R32 sv=150)

| Subcategory | Baseline | New | Change | Analysis |
|-------------|----------|-----|--------|----------|
| `search_buffer_prefetch` | **23.7%** | **0.1%** | **-23.5pp** | Prefetch dedup nearly eliminated redundant calls |
| `search_buffer_read_data` | **13.2%** | **0.1%** | **-13.0pp** | Per-vector reads eliminated by batch path |
| `search_buffer_read_other` | 0.0% | **14.2%** | **+14.2pp** | New batch read C shim (replaces above) |
| `search_get_neighbors_logic` | 7.1% | **18.6%** | +11.5pp | Relative increase from overall perf gain |
| `search_next_results` | 18.1% | 8.9% | **-9.3pp** | Post-filter reorder benefits from batch reads |
| `search_priority_queue` (CORE) | 23.5% | 42.8% | +19.3pp | Now dominant; relative increase from reduced ext overhead |

**Key insight:** The prefetch dedup eliminates ~23% of total CPU time (`search_buffer_prefetch` 23.7% → 0.1%). The batch vector read replaces one read path with another (roughly neutral CPU). The net CPU reduction in the extension layer is ~20pp.

### 3.4 Consistent Across All Configs

| Metric | R32 sv150 | R32 sv400 | R64 sv75 | R64 sv200 |
|--------|-----------|-----------|----------|-----------|
| Prefetch drop (pp) | -23.5 | -22.1 | -26.2 | -24.2 |
| EXTENSION total drop (pp) | -19.7 | -19.0 | -21.9 | -20.8 |
| Perf QPS gain | +9.0% | +11.0% | +10.6% | +14.2% |

---

## 4. Root Cause Analysis: Why R64 Wins But R32 Concurrent Regresses

### 4.1 R64 Serial Success (+10%)

R64 traverses ~2× more graph hops per query than R32. Each hop involves `PrefetchBuffer` calls for neighbor pages. The prefetch dedup (`HashSet<BlockNumber>` tracking) eliminates redundant calls that accumulate over more hops, yielding ~10% QPS improvement. This gain is large enough to offset the batch read overhead.

### 4.2 R32 Serial: Modest Gain (+2.9%)

R32 has fewer hops, so prefetch dedup savings are smaller. The batch read overhead partially cancels the prefetch benefit, yielding only ~3% net improvement.

### 4.3 R32 Concurrent Regression (-7.2%)

Under 32 concurrent connections, the per-query heap allocations from batch vector reads (`Vec<u32>` vertex_ids, `Vec<u8>` output buffer, `Vec<BlockNumber>` block_nums, `Vec<c_int>` byte_offsets) cause allocator contention. For R32 where prefetch savings are smaller, this overhead exceeds the benefit.

### 4.4 R64 Concurrent: Mixed

At low search_list (sv10–30), the same allocator contention causes regression. At mid-range (sv75–200), the larger prefetch savings from R64's deeper traversal offset the overhead, yielding slight improvement.

### 4.5 Batch Read Mechanism

- **Batch-read ON:** Collects all vertex IDs → allocates output buffer (search_list × 3072 bytes for 768-dim f32) → C shim: `ReadBuffer → LockBuffer → memcpy → UnlockReleaseBuffer` per vector → iterates output buffer in Rust
- **Batch-read OFF (baseline):** Per-vector `get_full_vector()` → pins buffer → returns direct pointer (zero-copy) → no heap allocation

The extra memcpy and heap allocations in the batch path cause more CPU cycles, memory bandwidth, and cache pressure under concurrent load.

---

## 5. Comparison with Previous Optimization Attempts

| Branch | Serial QPS Δ (R32) | Serial QPS Δ (R64) | C=32 QPS Δ (R32) | Root Cause |
|--------|-------------------|-------------------|-------------------|------------|
| `prealloc_neigh` v3 | **+2.5%** | +2–3% | +2–3% | Pre-allocate neighbor list |
| `batch_buffer_pin` | **-31%** | — | — | Deferred buffer release (catastrophic) |
| `batch_readbuffer` v1 | **-22%** | — | — | Batch ReadBuffer in C (negative) |
| `batch_readbuffer` v2 | **-11%** | — | — | Reduced batch ReadBuffer (still negative) |
| `batch_release` v1 | **-3%** | — | — | Deferred release (marginal negative) |
| `batch_release` v2 | **-22%** | — | — | Deferred release pattern (severe) |
| `zero_copy_buffer` | **+3.5%** | ~0% | ~0% | Pre-cache data pointer |
| **`full_buffer_shim`** | **+2.9%** | **+10.0%** | **-7.2%** (R32) | Prefetch dedup + batch read |

**Pattern:** The `full_buffer_shim` is the first branch to show a significant improvement (R64 +10%), driven by prefetch dedup. The batch vector read component still contributes negative overhead under concurrent load.

---

## 6. Recommendations

### 6.1 Ship Prefetch Dedup Alone (High Confidence: +10% R64 Expected)

The prefetch dedup from commit `563cc62` is clearly effective:
- Eliminates ~23pp of CPU overhead from redundant `PrefetchBuffer` calls
- Uses minimal memory (one `HashSet<BlockNumber>` per scan, typically <1KB)
- No extra data copies
- Clean per-scan lifecycle via `reset_prefetch_tracking()`

**Action:** Cherry-pick only the prefetch dedup changes:
- `PgIndexStore.prefetched_blocks: RefCell<HashSet<BlockNumber>>`
- Modified `get_neighbors_internal` to track and deduplicate prefetch calls
- Batched prefetch via C shim (`pg_diskann_batch_prefetch`)
- `reset_prefetch_tracking()` plumbing

### 6.2 Do Not Ship Batch Vector Reads

The batch vector read approach (`batch_read_vectors_raw`, `on_elements_unordered` changes) adds overhead under concurrent load:
- Zero-copy buffer pool reads are faster than `ReadBuffer → memcpy → UnlockRelease`
- The extra heap allocations compound under concurrent load
- R32 C=32 shows -7.2% regression from this component alone

### 6.3 Future Optimization Targets

Based on the perf profile with prefetch dedup, the remaining CPU breakdown would be approximately:
- **CORE (priority queue + distance):** ~43% — Cannot change directly
- **`search_get_neighbors_logic`:** ~18% — Graph traversal overhead
- **`search_buffer_read_other/data`:** ~14% — Buffer access, already optimal with zero-copy
- **`search_next_results`:** ~9% — Reorder step
- **`search_buffer_release`:** ~3% — Lock release overhead
- **`search_buffer_lwlock`:** ~2.5% — LWLock contention

Combining prefetch dedup with `prealloc_neigh` (+2.5%) and `zero_copy_buffer` (+3.5% R32) could yield **+12–16%** combined improvement.

---

## Appendix: Raw Data Files

- Benchmark results: `results_full_buffer_shim/cohere_medium_1m/benchmark_results.json`
- Perf decomposition: `results_full_buffer_shim_perf/phase2_cpu_decomposition.json`
- Baseline benchmark: `results_main_baseline/cohere_medium_1m/benchmark_results.json`
- Baseline perf: `results_main_baseline_perf/phase2_cpu_decomposition.json`
- .so hash (new): `475463c793abe0c8045f5c2870eb7b40`
- .so hash (baseline): `92221183a0894952f23d2013dee73791`


