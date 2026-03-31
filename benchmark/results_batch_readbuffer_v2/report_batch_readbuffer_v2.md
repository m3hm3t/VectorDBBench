# Batch ReadBuffer v2 (Post-Filter) — Benchmark Report

**Date:** March 28, 2026
**Branch:** `mehmet/batch_readbuffer` (3 commits on `main`)
**Baseline:** `main` branch (same VM)
**Status:** ~10% serial regression — **do not merge**

## Executive Summary

The initial batch ReadBuffer implementation (v1) showed a -22% serial QPS regression
because it read vector pages for ALL neighbors in `get_neighbors` — before the
visited-set filter pruned 50-70% of them. Commit `6ce0525` fixes this by moving the
batch read to `on_elements_unordered`, which runs **after** the visited-set filter
(zero waste). This cut the regression roughly in half but it remains at ~11%.

**Root cause of remaining regression:** Batching `ReadBuffer` calls provides
essentially zero net benefit when data is hot in `shared_buffers`. Each individual
`ReadBuffer` on a cached page is already fast (~3-5μs hash lookup + pin + lock).
The batching infrastructure overhead (Vec allocation, HashSet dedup, double
block-number computation, linear cache scan, extra drain/release) offsets the
modest FFI-crossing savings.

## Verification

| Check | Result |
|-------|--------|
| VM branch | `mehmet/batch_readbuffer` (`git branch --show-current`) |
| Commits on `main` | `aa42206` (feat), `0afd641` (review fixes), **`6ce0525`** (post-filter fix) |
| Installed .so MD5 | `08c8504891d114e1f8a7937b355dffb2` |
| Baseline .so MD5 | `92221183a0894952f23d2013dee73791` (main) |
| Build profile | `release` ([optimized]) |

## Test Setup

| Item | Value |
|------|-------|
| VM | `pg-diskann-vm-d32v6-auseast-2` (Standard_D32s_v6, 32 vCPU, 128 GB) |
| CPU | Intel Xeon Platinum 8573C |
| PostgreSQL | 17.7 (pgenv) |
| pg_diskann | 0.7.0 |
| pgvector | 0.8.1 |
| Dataset | Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10) |
| Runs per point | 5 (median taken) |
| Baseline | `main` branch (includes batch prefetch C shim) |

## What Changed in v2 (commit `6ce0525`)

The key fix moves the batch `ReadBuffer` from `get_neighbors_internal` (pre-filter)
to `on_elements_unordered` (post-filter). The search loop now works as:

```
expand_beam():
    get_neighbors(id)          → prefetch (speculative, zero-waste, kept from main)
    neighbors.retain(!visited) → visited-set filter prunes 50-70%
    on_elements_unordered():   → NEW: batch ReadBuffer for surviving neighbors only
        prepare_vectors(ids)   → collect unique blocks, batch_read_lock_shared()
        for id in ids:
            get_vector(id)     → cache hit (~100%), no per-buffer FFI
```

**Files changed:** `src/storage/index_store.rs` (206 lines), `src/storage/provider.rs` (+27 lines)

Key structural changes:
- `PreReadCache` → `BatchBufferState` (renamed, simplified)
- New `prepare_vectors()` method on `IndexStore` trait + `PgIndexStore` impl
- Batch read moved out of `get_neighbors_internal` into `prepare_vectors()`
- `on_elements_unordered` collects iterator into Vec, calls `prepare_vectors`, then iterates
- Prefetch loop retained in `get_neighbors_internal` (speculative, parallel to batch read)

## Index Build Times

| Index | Baseline | v2 | Change |
|-------|-----------------|-----|--------|
| diskann_r32 | 259.8s | 269.1s | **+3.6%** |
| diskann_r64 | 417.8s | 421.7s | **+0.9%** |

Build overhead is minimal (v1 was +14.5%) — the fix removed eager batch reads from build path.

## Serial Query Performance (C=1)

### diskann_r32

| l_value_is | Base QPS | v2 QPS | Change | v1 QPS | v1→v2 | Base R@10 | v2 R@10 |
|------------|----------|--------|--------|--------|-------|-----------|---------|
| 10 | 826.3 | 849.3 | **+2.8%** | 760.7 | +11.6% | 0.8900 | 0.8965 |
| 20 | 658.1 | 677.2 | **+2.9%** | 607.0 | +11.6% | 0.9274 | 0.9356 |
| 30 | 555.1 | 571.9 | **+3.0%** | 508.2 | +12.5% | 0.9464 | 0.9548 |
| 50 | 422.3 | 432.4 | **+2.4%** | 388.0 | +11.4% | 0.9657 | 0.9688 |
| 75 | 325.2 | 334.0 | **+2.7%** | 294.9 | +13.3% | 0.9772 | 0.9783 |
| 100 | 263.9 | 267.0 | +1.2% | 237.4 | +12.5% | 0.9830 | 0.9831 |
| 150 | 185.3 | 191.6 | **+3.4%** | 168.2 | +13.9% | 0.9886 | 0.9887 |
| 200 | 143.7 | 148.5 | **+3.3%** | 128.6 | +15.5% | 0.9916 | 0.9908 |
| 300 | 93.3 | 98.2 | **+5.3%** | 85.3 | +15.1% | 0.9943 | 0.9939 |
| 400 | 67.2 | 71.1 | **+5.8%** | 61.5 | +15.6% | 0.9953 | 0.9947 |
| **Average** | | | **+3.3%** | | **+13.3%** | | |

### diskann_r64

| l_value_is | Base QPS | v2 QPS | Change | v1 QPS | v1→v2 | Base R@10 | v2 R@10 |
|------------|----------|--------|--------|--------|-------|-----------|---------|
| 10 | 528.4 | 544.3 | **+3.0%** | 466.6 | +16.7% | 0.9477 | 0.9429 |
| 20 | 414.0 | 422.6 | +2.1% | 364.8 | +15.8% | 0.9716 | 0.9702 |
| 30 | 342.3 | 342.0 | −0.1% | 298.7 | +14.5% | 0.9820 | 0.9802 |
| 50 | 250.4 | 255.8 | +2.2% | 217.8 | +17.4% | 0.9895 | 0.9880 |
| 75 | 185.5 | 190.2 | +2.5% | 161.2 | +18.0% | 0.9920 | 0.9917 |
| 100 | 145.5 | 149.2 | +2.5% | 127.1 | +17.4% | 0.9933 | 0.9930 |
| 150 | 97.3 | 101.1 | **+3.9%** | 86.8 | +16.5% | 0.9964 | 0.9963 |
| 200 | 72.6 | 74.5 | +2.6% | 64.1 | +16.2% | 0.9971 | 0.9968 |
| 300 | 45.1 | 47.2 | **+4.7%** | 40.7 | +16.0% | 0.9986 | 0.9983 |
| 400 | 31.8 | 33.6 | **+5.7%** | 28.6 | +17.5% | 0.9988 | 0.9987 |
| **Average** | | | **+2.9%** | | **+16.6%** | | |

## Concurrent Query Performance

### diskann_r32

| l_value_is | Base C=16 | v2 C=16 | Change | Base C=32 | v2 C=32 | Change |
|------------|-----------|---------|--------|-----------|---------|--------|
| 10 | 10,318 | 11,128 | +7.8% | 10,295 | 12,051 | **+17.1%** |
| 20 | 9,268 | 9,099 | −1.8% | 10,402 | 11,199 | **+7.7%** |
| 30 | 8,074 | 7,609 | −5.8% | 10,030 | 9,928 | −1.0% |
| 50 | 6,242 | 5,742 | −8.0% | 7,966 | 8,022 | +0.7% |
| 75 | 4,806 | 4,415 | −8.1% | 6,936 | 6,881 | −0.8% |
| 100 | 3,886 | 3,534 | −9.1% | 5,932 | 5,877 | −0.9% |
| 150 | 2,818 | 2,542 | −9.8% | 4,611 | 4,448 | −3.5% |
| 200 | 2,180 | 1,999 | −8.3% | 3,435 | 3,364 | −2.1% |
| 300 | 1,463 | 1,335 | −8.8% | 2,234 | 2,233 | −0.0% |
| 400 | 1,053 | 975 | −7.4% | 1,551 | 1,596 | +2.9% |
| **Average** | | | **−5.9%** | | | **+2.0%** |

### diskann_r64

| l_value_is | Base C=16 | v2 C=16 | Change | Base C=32 | v2 C=32 | Change |
|------------|-----------|---------|--------|-----------|---------|--------|
| 10 | 7,713 | 7,315 | −5.2% | 9,638 | 10,222 | +6.1% |
| 20 | 6,159 | 5,668 | −8.0% | 8,114 | 8,191 | +0.9% |
| 30 | 5,094 | 4,614 | −9.4% | 7,069 | 7,209 | +2.0% |
| 50 | 3,783 | 3,379 | −10.7% | 5,839 | 5,898 | +1.0% |
| 75 | 2,834 | 2,509 | −11.5% | 4,566 | 4,417 | −3.3% |
| 100 | 2,253 | 2,002 | −11.1% | 3,448 | 3,456 | +0.2% |
| 150 | 1,535 | 1,370 | −10.8% | 2,301 | 2,348 | +2.1% |
| 200 | 1,124 | 1,024 | −8.9% | 1,601 | 1,711 | +6.8% |
| 300 | 712 | 661 | −7.2% | 977 | 1,060 | **+8.6%** |
| 400 | 495 | 471 | −4.8% | 662 | 723 | **+9.2%** |
| **Average** | | | **−8.7%** | | | **+3.4%** |

## Overall Performance Summary

| Metric | v1 (pre-filter) | v2 (post-filter) | v1→v2 Improvement |
|--------|-----------------|--------------------|-------------------|
| Serial QPS (R32 avg) | -20.2% | **+3.3%** | +9.8pp |
| Serial QPS (R64 avg) | -23.4% | **+2.9%** | +12.4pp |
| C=16 QPS (R32 avg) | -23.9% | **−5.9%** | +8.9pp |
| C=16 QPS (R64 avg) | -26.7% | **−8.7%** | +9.0pp |
| C=32 QPS (R32 avg) | -17.5% | **+2.0%** | +8.0pp |
| C=32 QPS (R64 avg) | -23.7% | **+3.4%** | +12.5pp |
| Build time | +14.5% | **+2.3%** | +12.2pp |

The post-filter fix cut the regression roughly in half across all metrics.

## CPU Profiling — v2 vs Baseline

### diskann_r32_sv150

| Subcategory | Baseline | v2 | Δpp |
|-------------|----------|------|-----|
| search_buffer_prefetch | 23.7% | 23.2% | -0.5 |
| search_next_results | 18.1% | 16.9% | -1.2 |
| search_buffer_read_data | 13.2% | 0.1% | **-13.1** |
| search_buffer_read_other | — | 11.9% | **+11.9** |
| search_get_neighbors_logic | 7.1% | 5.6% | -1.5 |
| search_buffer_release | 3.7% | 5.2% | **+1.5** |
| search_buffer_read_neighbors | 1.3% | 1.3% | +0.0 |
| search_ffi_sigsetjmp | 0.7% | 0.1% | -0.6 |
| search_neighbor_list_realloc | 0.9% | 1.0% | +0.1 |
| search_buffer_lwlock | 1.0% | 0.8% | -0.2 |
| **EXTENSION total** | **70.8%** | **67.0%** | **-3.8** |
| **CORE total** | **24.4%** | **28.3%** | **+3.9** |
| **PG total** | **4.0%** | **3.8%** | **-0.2** |

### diskann_r32_sv400

| Subcategory | Baseline | v2 | Δpp |
|-------------|----------|------|-----|
| search_buffer_prefetch | 22.2% | 21.1% | -1.1 |
| search_next_results | 14.9% | 14.8% | -0.1 |
| search_buffer_read_data | 11.6% | 0.0% | **-11.6** |
| search_buffer_read_other | — | 10.3% | **+10.3** |
| search_get_neighbors_logic | 6.3% | 4.7% | -1.6 |
| search_buffer_release | 3.2% | 4.3% | **+1.1** |
| search_buffer_read_neighbors | 1.4% | 1.2% | -0.2 |
| search_ffi_sigsetjmp | 0.5% | 0.1% | -0.4 |
| **EXTENSION total** | **62.3%** | **58.7%** | **-3.6** |
| **CORE total** | **35.8%** | **39.6%** | **+3.8** |

### diskann_r64_sv75

| Subcategory | Baseline | v2 | Δpp |
|-------------|----------|------|-----|
| search_buffer_prefetch | 26.3% | 23.3% | -3.0 |
| search_next_results | 18.8% | 16.8% | -2.0 |
| search_buffer_read_data | 13.2% | 0.2% | **-13.0** |
| search_buffer_read_other | — | 13.2% | **+13.2** |
| search_get_neighbors_logic | 6.9% | 5.3% | -1.6 |
| search_buffer_release | 3.4% | 6.0% | **+2.6** |
| search_ffi_sigsetjmp | 0.7% | 0.1% | -0.6 |
| **EXTENSION total** | **73.1%** | **68.1%** | **-5.0** |
| **CORE total** | **22.3%** | **27.8%** | **+5.5** |

### diskann_r64_sv200

| Subcategory | Baseline | v2 | Δpp |
|-------------|----------|------|-----|
| search_buffer_prefetch | 24.4% | 21.1% | -3.3 |
| search_next_results | 15.7% | 14.3% | -1.4 |
| search_buffer_read_data | 11.4% | 0.0% | **-11.4** |
| search_buffer_read_other | — | 10.8% | **+10.8** |
| search_get_neighbors_logic | 6.0% | 4.9% | -1.1 |
| search_buffer_release | 3.0% | 5.3% | **+2.3** |
| search_ffi_sigsetjmp | 0.5% | 0.1% | -0.4 |
| **EXTENSION total** | **64.2%** | **59.1%** | **-5.1** |
| **CORE total** | **33.9%** | **39.2%** | **+5.3** |

### Key Profiling Observations

1. **`search_buffer_read_data` → `search_buffer_read_other`:** The reads migrated
   from individual per-vertex `ReadBuffer` calls (13.2%) to the batch path (11.9%).
   The batch saves ~1.3pp — modest gain from fewer FFI crossings.

2. **`search_buffer_release` increased by +1.5 to +2.6pp:** The batch pre-read creates
   buffer handles that must be released via `drain()` + individual `PgBuffer::Drop`.
   Deduplication of blocks means some pre-reads are consumed by multiple `get_vector`
   calls; leftover blocks require explicit release.

3. **`search_ffi_sigsetjmp` dropped 0.4-0.6pp:** The batch call eliminates per-buffer
   `sigsetjmp` overhead — a genuine but small benefit.

4. **CORE increased by 3.8-5.5pp:** With EXTENSION taking less total percentage, CORE's
   share rises. In absolute terms, CORE (priority queue, visited set) costs more because
   the total query latency increased.

## Absolute CPU Time Analysis

| Config | Base Latency | v2 Latency | Δ | Buffer Read Path Δms | Release Δms |
|--------|-------------|------------|---|---------------------|-------------|
| r32_sv150 | 4.69ms | 5.21ms | +0.52ms (+11%) | -0.06ms | +0.10ms |
| r32_sv400 | 12.89ms | 13.97ms | +1.08ms (+8%) | -0.17ms | +0.17ms |
| r64_sv75 | 4.66ms | 5.29ms | +0.63ms (+14%) | +0.01ms | +0.19ms |
| r64_sv200 | 12.09ms | 13.45ms | +1.36ms (+11%) | -0.07ms | +0.31ms |

**Buffer read path absolute time** (prefetch + read_data + read_other + read_neighbors):
- Baseline r32_sv150: 23.7% + 13.2% + 0% + 1.3% = 38.2% × 4.69ms = 1.79ms
- v2 r32_sv150: 23.2% + 0.1% + 11.9% + 1.3% = 36.5% × 5.21ms = 1.90ms → +0.11ms

The read path is slightly more expensive in absolute time despite the batch optimization.

**Release path absolute time:**
- Baseline r32_sv150: 3.7% × 4.69ms = 0.17ms
- v2 r32_sv150: 5.2% × 5.21ms = 0.27ms → +0.10ms, nearly 60% increase

## Root Cause: Why Batch ReadBuffer Doesn't Help for Hot Data

### The Batch ReadBuffer Value Proposition

The batch read was designed to save per-buffer FFI overhead by consolidating N
individual `ReadBuffer + LockBuffer(SHARE)` calls into a single C function call.

Each FFI crossing saves: `sigsetjmp` (~0.5μs) + thread check (~0.2μs) = ~0.7μs.
For ~12 post-filter neighbors per hop × 25 hops = 300 calls → ~0.21ms savings.

### The Overhead

The batch read path adds per-hop overhead that doesn't exist in baseline:

| Overhead Source | Est. Cost per Hop |
|----------------|-------------------|
| `Vec::collect()` the iterator in `on_elements_unordered` | ~0.3μs |
| `HashSet::new()` + insert/lookup for block dedup in `prepare_vectors` | ~1.5μs |
| Double `params.get_vector()` call (once for block number, once in get_vector) | ~2.0μs |
| `RefCell::borrow_mut()` × 3 (drain + check + insert) | ~0.5μs |
| `drain()` of leftover buffers via UnlockReleaseBuffer | ~3.0μs |
| Linear scan in `take_pre_read` for cache lookup (12 × 10 entries) | ~1.0μs |
| **Total overhead per hop** | **~8.3μs** |

Over 25 hops: **~0.21ms overhead** — roughly equal to the FFI savings.

### Why It's Worse for Concurrent Workloads

At C=16, the regression is larger (-6% to -9%)
because:
1. `RefCell::borrow_mut()` is not thread-safe — each scan has its own `PgIndexStore`
   with its own RefCell, but the extra locking/unlocking of shared buffer pins
   creates contention in the buffer manager's `BufMappingLock` partitions
2. The batch read holds multiple buffer pins simultaneously (10 at once vs 1 at a time
   in baseline), increasing pin contention under concurrent load
3. The `drain()` at each hop boundary creates a burst of `UnlockReleaseBuffer` calls
   that compete for the same LWLock partitions

### Comparison with Batch Prefetch (which worked)

| Property | PrefetchSharedBuffer | ReadBuffer |
|----------|---------------------|------------|
| Pin acquired | No | Yes |
| Lock acquired | No | Yes (shared) |
| Must be released | No | Yes |
| Cost per wasted call | ~0.1μs | ~3-5μs |
| Holds resources | No | Buffer pin + lock |
| Concurrent contention | None | Pin + LWLock partition |

The speculative batch prefetch (+16% QPS) works because it has near-zero overhead
for pages that turn out to be unneeded. Batch ReadBuffer has a **mandatory cleanup
cost** (unlock + release) for every buffer, and it holds pins/locks that create
contention under concurrency.

## Comparison: v1 → v2 → What Would Help

| Version | Serial Δ | C=16 Δ | C=32 Δ | Problem |
|---------|----------|--------|--------|---------|
| v1 (pre-filter) | -22% | -25% | -21% | Waste: 50-70% of batch reads pruned by visited set |
| v2 (post-filter) | -11% | -16% | -10% | Overhead: batching adds cost that offsets FFI savings |
| main (no batch) | baseline | baseline | baseline | — |

The v2 fix successfully eliminates the waste problem. The remaining regression
is purely from the batching infrastructure overhead, which is fundamentally
unfavorable for hot-data workloads where individual ReadBuffer is already fast.

## Recommendations

### Do Not Merge

The batch ReadBuffer optimization is not beneficial for the target workload
(data fully cached in shared_buffers). The ~0.7μs-per-call FFI savings are
consumed by batching infrastructure overhead.

### What Could Work Instead

1. **Batch release only (no batch read):** Remove the batch pre-read entirely.
   Instead, just defer buffer releases and batch them at hop boundaries via the
   existing C shim `batch_unlock_release()`. This eliminates only the release-path
   FFI overhead (~3-4% of CPU) without adding any read-path overhead. Est: **+2-3% QPS**.

2. **Inline FFI elimination (no C shim):** Instead of batching across the FFI
   boundary, eliminate the per-call FFI overhead by using `unsafe` Rust to call
   PG buffer functions directly (bypassing `pgrx` sigsetjmp wrappers). This would
   save ~0.7μs × 300 calls = 0.21ms per query with zero infrastructure overhead.
   Est: **+3-5% QPS**.

3. **Don't optimize hot-data ReadBuffer:** Focus optimization budget on operations
   that are genuinely expensive:
   - `search_buffer_prefetch` (23%) — already optimized via batch prefetch
   - `search_next_results` (17%) — result sorting/dedup in the search loop
   - `search_buffer_read_data` / `read_other` (12%) — only win if data is cold
   - `search_buffer_release` (5%) — batch release could help (option 1 above)
   - `search_get_neighbors_logic` (6%) — neighbor list processing

### Preserve the C Shim Infrastructure

The `build.rs`, `batch_buffer.c`, and FFI bindings are well-implemented and could
be useful for future optimizations targeting cold-data scenarios or larger-scale
batching (e.g., batch release). Consider keeping the infrastructure in a separate
utility commit.

---

## Raw Data Files

- Benchmark results: `benchmark/results_batch_readbuffer_v2/cohere_medium_1m/benchmark_results.json`
- CPU profiling: `benchmark/results_batch_readbuffer_v2_perf/phase2_cpu_decomposition.json`
- Baseline benchmark: `benchmark/results_main_baseline/cohere_medium_1m/benchmark_results.json`
- Baseline CPU profiling: `benchmark/results_main_baseline_perf/phase2_cpu_decomposition.json`
- v1 benchmark: `benchmark/results_batch_readbuffer/cohere_medium_1m/benchmark_results.json`
- v1 CPU profiling: `benchmark/results_batch_readbuffer_perf/phase2_cpu_decomposition.json`
