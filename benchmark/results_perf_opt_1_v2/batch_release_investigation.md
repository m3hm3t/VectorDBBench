# Batch Release Investigation: Why It Hurts Performance

**Date:** 2026-04-02
**Branch:** `mehmet/perf_opt_1` (commit `3525eb8`)
**VM:** Azure Standard_D32s_v6, 20.213.73.125
**Extension:** pg_diskann 0.7.1, PostgreSQL 17.7

---

## Background

The `mehmet/perf_opt_1` branch combines three optimizations:

1. **batch_prefetch** — Batches `PrefetchBuffer` calls via C shim + tracks already-prefetched blocks in a `HashSet<BlockNumber>` to avoid redundant prefetches
2. **batch_release** — Defers `UnlockReleaseBuffer` calls during `fill_distances`, collecting raw buffer handles in a `Vec` and flushing them in batch via a C shim
3. **prealloc_neigh** — Pre-allocates `Vec` in `get_neighbors` with `max_neighbors` capacity

When the combined branch was benchmarked, **prefetch and batch_release did not stack** — enabling batch_release via its GUC (`diskann.enable_batch_release`) **degraded** performance. This report documents the root-cause investigation.

---

## Corrected Baseline Decomposition

The `prealloc_v3` results were collected on a **different VM** (Australia East, `pg-diskann-vm-d32v6-auseast-2`). Cross-VM comparison inflated prealloc's apparent gain. The correct numbers from the same-VM A/B test in the [prealloc report](../results_prealloc_v3/report_prealloc_v3.md):

| Optimization | Serial QPS Gain | Concurrent C=32 Gain | Source |
|---|---|---|---|
| prealloc alone | **+2.5%** avg | **+2.7%** avg | Same-VM A/B on auseast |
| perf_opt_1 (prefetch+prealloc, BR=OFF) | **+18–22%** | **+5–10%** | East US VM vs baseline |
| batch_release alone | **−9% to −12%** | **−7% to −16%** | East US VM vs baseline |

**batch_release is harmful in isolation** — not just when combined with prefetch.

---

## Benchmark Data: batch_release=OFF vs ON

All data collected on `mehmet/perf_opt_1` branch (same binary, same index, GUC toggle only).

### Serial QPS (East US VM, diskann_r32)

| SV | Baseline | BR-only | BR Δ% | PO1 (BR=OFF) | PO1 Δ% |
|-:|:-:|:-:|:-:|:-:|:-:|
| 10 | 826.3 | 733.0 | **−11.3%** | 971.4 | +17.6% |
| 20 | 658.1 | 593.6 | **−9.8%** | 796.4 | +21.0% |
| 30 | 555.1 | 497.0 | **−10.5%** | 669.3 | +20.6% |
| 50 | 422.3 | 377.8 | **−10.5%** | 511.7 | +21.2% |
| 75 | 325.2 | 288.8 | **−11.2%** | 390.2 | +20.0% |
| 100 | 263.9 | 232.7 | **−11.8%** | 317.3 | +20.2% |
| 150 | 185.3 | 166.7 | **−10.0%** | 226.7 | +22.3% |
| 200 | 143.7 | 128.9 | **−10.3%** | 171.9 | +19.6% |
| 300 | 93.3 | 84.7 | **−9.2%** | 113.6 | +21.8% |
| 400 | 67.2 | 61.5 | **−8.5%** | 80.6 | +19.9% |

### Concurrent C=32 QPS

| SV | Baseline | BR-only | BR Δ% | PO1 (BR=OFF) | PO1 Δ% |
|-:|:-:|:-:|:-:|:-:|:-:|
| 10 | 10,295 | 10,327 | +0.3% | 11,160 | +8.4% |
| 20 | 10,402 | 9,658 | **−7.2%** | 10,896 | +4.7% |
| 30 | 10,030 | 8,432 | **−15.9%** | 10,769 | +7.4% |
| 50 | 7,967 | 6,915 | **−13.2%** | 8,588 | +7.8% |
| 75 | 6,936 | 6,189 | **−10.8%** | 7,571 | +9.1% |
| 100 | 5,932 | 5,216 | **−12.1%** | 6,252 | +5.4% |
| 150 | 4,611 | 4,032 | **−12.6%** | 5,032 | +9.1% |
| 200 | 3,435 | 3,035 | **−11.7%** | 3,767 | +9.7% |
| 300 | 2,234 | 1,994 | **−10.7%** | 2,392 | +7.1% |
| 400 | 1,551 | 1,384 | **−10.8%** | 1,652 | +6.5% |

### P99 Latency — Serial (ms)

| SV | Baseline | BR-only | BR Δ% | PO1 (BR=OFF) | PO1 Δ% |
|-:|:-:|:-:|:-:|:-:|:-:|
| 10 | 1.82 | 2.02 | +10.8% | 1.50 | −17.5% |
| 50 | 3.19 | 3.57 | +11.9% | 2.71 | −15.0% |
| 100 | 4.79 | 5.46 | +14.1% | 3.98 | −16.8% |
| 200 | 8.83 | 9.99 | +13.1% | 7.66 | −13.3% |
| 400 | 20.34 | 22.26 | +9.4% | 17.58 | −13.6% |

---

## Perf Profiling

Profiled `perf_opt_1` with `perf record -F 997 --call-graph fp` on a single backend running 3000 queries at sv=50, toggling `diskann.enable_batch_release` between runs.

### Top Symbols Comparison

| Symbol | BR=OFF | BR=ON | Δpp | Category |
|--------|-------:|------:|----:|----------|
| `V4::run_function_with_2` (SIMD distance) | 22.32% | 20.24% | −2.08 | CORE |
| `hash_search_with_hash_value` | 12.44% | 13.91% | **+1.47** | PG buffer hash |
| `PinBuffer` | 10.63% | 10.20% | −0.43 | PG buffer mgr |
| `search_internal` (graph traversal) | 9.86% | 10.90% | +1.04 | CORE |
| `NeighborPriorityQueue::insert` | 6.55% | 5.71% | −0.84 | CORE |
| `LWLockRelease` | 3.85% | 2.92% | **−0.93** | PG buffer mgr |
| `LWLockAttemptLock` | 2.58% | 2.89% | +0.31 | PG buffer mgr |
| `HashMap::insert` (prefetch tracking) | 2.42% | 2.22% | −0.20 | Extension |
| `BuildHasher::hash_one` | 1.28% | 1.49% | +0.21 | Rust hashing |
| `get_neighbors` | 1.38% | 1.20% | −0.18 | Extension |
| `hash_bytes` | 0.70% | 1.11% | **+0.41** | PG hashing |
| `UnpinBufferNoOwner` | 0.95% | 0.92% | −0.03 | PG buffer mgr |
| `ResourceOwnerForget` | — | **0.75%** | **+0.75** | **NEW** |
| `SipHasher::write` | — | **0.47%** | **+0.47** | **NEW** |
| `uint32_hash` | — | **0.43%** | **+0.43** | **NEW** |
| `GetPrivateRefCountEntry` | 0.40% | 0.48% | +0.08 | PG buffer mgr |

### perf stat (hardware counters, 500 queries at sv=50)

| Counter | BR=OFF | BR=ON | Δ% |
|---------|-------:|------:|---:|
| Minor faults | 2,234 | 2,766 | **+23.8%** |
| Context switches | 389 | 403 | +3.6% |
| Wall time (s) | 1.64 | 1.75 | +6.7% |

### QPS from profiling runs (3000 queries, sv=50)

| | BR=OFF | BR=ON | Δ% |
|---|:-:|:-:|:-:|
| QPS | **339.0** | **326.6** | **−3.7%** |

---

## Root Cause Analysis

### What batch_release does

In `fill_distances` (called for each beam-search hop), the baseline code reads a vector from a PG buffer page, computes a distance, and immediately releases the buffer via `PgBuffer::drop()` → `UnlockReleaseBuffer`.

Batch_release changes this flow:
1. After computing the distance, call `v.into_raw_buffer()` → `buffer.into_raw()` → `std::mem::forget(self)` to extract the raw `Buffer` handle without calling Drop
2. Push the handle into a `Vec<Buffer>` (capacity 64)
3. When the vec reaches 64 entries (or at hop boundary), call `pg_diskann_batch_unlock_release()` which loops over all handles calling `UnlockReleaseBuffer`

### Why it's slower

**1. `ResourceOwnerForget` is new overhead (+0.75pp)**

When `PgBuffer::into_raw()` calls `std::mem::forget(self)`, it prevents Rust's Drop from running. But PostgreSQL's `ResourceOwner` subsystem has already tracked the buffer pin via `ResourceOwnerRemember` (done during `ReadBuffer`). The deferred `UnlockReleaseBuffer` still must call `ResourceOwnerForget` to untrack the pin — this is a hash-table removal operation in PG's resource tracking layer.

In the baseline flow, `ResourceOwnerForget` happens inline within `UnlockReleaseBuffer` → `ReleaseBuffer` → `UnpinBuffer`. The cost is the same per-buffer, but the batch_release path accumulates up to 64 unfreed entries in PG's ResourceOwner hash table between flushes, degrading hash lookup performance for all buffer operations during that window.

**2. Hash table overhead increases (+1.31pp total)**

Three new symbols appear in the BR=ON profile:
- `hash_bytes` (+0.41pp) — PG's internal hash function
- `SipHasher::write` (+0.47pp) — Rust's hash for the deferred Vec
- `uint32_hash` (+0.43pp) — PG uint32 hashing in ResourceOwner

These sum to **+1.31pp** of new hashing work caused by larger ResourceOwner hash tables and the `Vec<Buffer>` management overhead.

**3. `LWLockRelease` savings are insufficient (−0.93pp)**

The only saving is from `LWLockRelease` dropping by 0.93pp — but this is more than offset by the 0.75pp `ResourceOwnerForget` + 1.31pp hash overhead = **+2.06pp** of new cost.

**4. More minor page faults (+23.8%)**

The deferred Vec allocations and larger PG ResourceOwner hash tables cause 532 additional minor faults per 500-query run.

### Why batching UnlockReleaseBuffer doesn't work

The original hypothesis was that the FFI cost of individual `UnlockReleaseBuffer` calls was significant. Profiling disproves this:

- The FFI crossing itself (Rust→C function call) is negligible (<0.1% CPU)
- The real cost is inside PG's buffer manager: `PinBuffer`, `hash_search_with_hash_value`, `LWLockRelease` — each ~3–12% of CPU
- These per-buffer operations cannot be batched — PG processes one buffer at a time regardless of whether the C shim calls them in a loop or Rust calls them individually
- The batch_release C shim's loop is functionally identical to what happens in normal Drop-based cleanup, except it adds `Vec` management and degrades PG's ResourceOwner hash table performance

---

## Interference with batch_prefetch

The prefetch tracking optimization saves CPU by maintaining a `HashSet<BlockNumber>` to skip redundant `PrefetchBuffer` calls. This saves ~2pp from `hash_search_with_hash_value` (fewer calls into PG's buffer hash table).

Batch_release counteracts this by:
1. Growing PG's `ResourceOwner` hash table (more entries between flushes) → slower lookups for ALL PG buffer operations including prefetch
2. Adding `hash_search_with_hash_value` overhead (+1.47pp) that partially cancels prefetch's savings

Under concurrency (C=32), the interference is worse because 32 backends each have inflated ResourceOwner tables, increasing contention on PG's shared buffer hash partitions.

---

## Other Buffer Optimization Experiments

All tested on the same East US VM against `main_baseline_v2`:

| Experiment | Serial sv=10 | Serial sv=100 | Notes |
|---|---|---|---|
| `main_baseline_v2` | 826.3 (ref) | 263.9 (ref) | |
| `batch_buffer_pin` | 642.1 (−22.3%) | 201.0 (−23.8%) | Batched pin acquisition — worse |
| `batch_readbuffer_v2` | 849.3 (+2.8%) | 267.0 (+1.2%) | Batched ReadBuffer — marginal |
| `batch_release_v2` | 733.0 (−11.3%) | 232.7 (−11.8%) | Deferred release — harmful |
| `full_buffer_shim` | 833.9 (+0.9%) | 269.1 (+2.0%) | All buffer ops via C shim — negligible |
| `zero_copy_buffer` | 857.1 (+3.7%) | 273.6 (+3.7%) | Avoid data copy — small gain |
| `prealloc_v3` (cross-VM!) | 972.9 | 307.3 | Different VM — not comparable |
| `perf_opt_1_v2` (BR=OFF) | 971.4 (+17.6%) | 317.3 (+20.2%) | prefetch + prealloc |

**Conclusion from all experiments:** PG buffer operations cannot be meaningfully optimized by batching at the shim/FFI level. The bottleneck is inside PG's buffer manager (hash tables, LWLocks, pin counting), which processes one buffer at a time regardless. The only successful buffer-related optimization is **avoiding redundant operations** (prefetch tracking).

---

## Recommendation

1. **Remove `batch_release` from `perf_opt_1`** — It cannot be made compatible with prefetch. The fundamental approach (deferring `UnlockReleaseBuffer`) adds more overhead than it saves.

2. **Keep `batch_prefetch` + `prealloc_neigh`** — These are the productive optimizations:
   - batch_prefetch: +18–22% serial from avoiding redundant PrefetchBuffer calls
   - prealloc_neigh: +2.5% serial from avoiding Vec reallocation

3. **Default `diskann.enable_batch_release` to OFF** even if the code remains, as a safety measure.

4. **Future buffer optimization direction:** Instead of batching release, focus on reducing the number of buffer reads (e.g., caching vector data in Rust memory, or the `mehmet/cache-diskann-index-across-scans` approach that caches the index struct across scans).
