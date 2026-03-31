# pg_diskann Performance — Observations & Optimization Progress

**Date:** March 30, 2026
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)
**VM:** Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM)
**PostgreSQL 17.7** — pgvector 0.8.1 (HNSW), pg_diskann 0.7.0 (DiskANN)

---

## 1. Observations Summary

We benchmarked HNSW (pgvector) vs DiskANN (pg_diskann) on the same VM, dataset, and PostgreSQL configuration, followed by three rounds of Linux `perf` profiling (cpu-clock sampling at 999 Hz, page-fault tracing, differential flamegraphs). All data fits in shared_buffers — queries are served entirely from memory.

### Key Metrics

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Gap |
|--------|----------------|---------------------|-----|
| QPS at ~0.99 recall | 263 | 193 | 1.36× |
| QPS at ~0.997 recall | 141 | 96 (R32) / 101 (R64) | 1.47× |
| P50 latency at ~0.99 | 3.84 ms | 5.23 ms | +1.39 ms |
| Buffer throughput | 984 bufs/ms | 630 bufs/ms | 56% gap |
| Page faults (30s) | ~10 | 130K–162K | 13,000× |
| Extension CPU overhead | 0% (compiled into PG) | 65–75% | — |
| Concurrent QPS (C=32) | 6,624 | 4,563 | 1.45× |

### Three Profiling-Confirmed Root Causes

**Root Cause #1 — Per-buffer FFI overhead (largest contributor):**
Each buffer operation (prefetch, read, release) crosses the Rust→C FFI boundary, adding `sigsetjmp` + `check_active_thread` + pgrx wrapper overhead per call. DiskANN processes 630 bufs/ms vs HNSW's 984 bufs/ms — a 56% per-buffer efficiency gap. At ~4,000 buffer ops per query (at 0.99 recall), this accumulates to the majority of the latency gap.

**Root Cause #2 — Per-scan heap allocation (page faults):**
pg_diskann recreates `DiskANNIndex` per scan, negating the upstream library's `ObjectPool<SearchScratch>` pooling. This causes 130K–162K minor page faults per 30s (vs ~10 for HNSW) as memory is freed and re-faulted each scan.


**Root Cause #3 — Extension lifecycle overhead:**
Per-scan Tokio async runtime creation/destruction, per-query telemetry emission via `ereport`, and unbatched buffer pin/unpin. ~12,000 FFI boundary crossings per query.

The workload is 100% CPU-bound — zero I/O waits, zero lock waits.

---

## 2. Optimization Plan Overview

9 optimizations identified from profiling. After code verification against diskann v0.41, items originally attributed to the upstream library (#1, #6, #7) were found to already be implemented upstream — the actual issues are in the pg_diskann extension layer. P1 #7 (Tokio runtime reuse) was merged into P0 #1 (cache DiskANNIndex) since both are solved by the same fix. P0 #5 (amcostestimate) and P2 #11 (quantization) were removed as out of scope.

| Priority | Items | Target CPU / Metric | Expected Outcome |
|----------|-------|---------------------|------------------|
| P0 (High) | #1 (incl. former #7), #2, #3, #4 | Page faults + Tokio + 26–29% prefetch + 14–17% buffer ops | +15–20% QPS, eliminate page faults |
| P1 (Medium) | #6, #8, #9 | 0.9% prefetch dedup + 56% bufs/ms gap + TOAST | +3–5% additional QPS |
| P2 (Long-term) | #10, #12 | Buffer locality + telemetry | Potential to surpass HNSW |

After all P0+P1: estimated ~260–270 QPS at 0.99 recall, ~1.0× gap (parity with HNSW's 263 QPS).

---

## 3. Optimization #1 — Batch Prefetch + C Shim [COMPLETED]

**Plan items addressed:** P0 #2 (Reduce PrefetchSharedBuffer calls, 26–29% CPU) + P1 #8 (C shim for hot buffer loop, partial)
**Status:** Completed and benchmarked

### What Changed

Before this optimization, the DiskANN search loop had a separate prefetch pass that iterated over all neighbors and called `PrefetchSharedBuffer` individually — one Rust→C FFI call per neighbor, per hop. This was the #1 CPU hotspot at 28.9% of total CPU time.

The optimization merges prefetch calls into the neighbor iteration loop via a C shim function. Instead of a separate Rust→C FFI call for each prefetch, the shim receives a batch of page IDs in a single FFI call and prefetches them within C. Redundant prefetches (for already-cached pages) are deduplicated.

**Before:**
```
for each neighbor:
    Rust → C: PrefetchSharedBuffer(page_id)    // FFI overhead per call
then:
    for each neighbor:
        Rust → C: ReadBuffer(page_id)           // separate pass
```

**After:**
```
Rust → C: batch_prefetch_and_iterate(page_ids[], count)   // ONE FFI call
    // Inside C — prefetch + dedup inline with neighbor iteration
```

### Measured Results

| Metric | Before | After | Change |
|--------|--------|-------|--------|
| Serial QPS (mean across all L_is) | baseline | +16.2% | **+16.2%** |
| Concurrent QPS (mean) | baseline | +9.9% | **+9.9%** |
| Build time (R=32) | 291.5s | 255.7s | **-12.3%** |
| Build time (R=64) | 450.5s | 393.0s | **-12.8%** |
| Recall@10 | baseline | ≤±0.003 | **unchanged** |
| Index size | 4,080 / 4,254 MB | identical | **0%** |

Serial improvement by search list size (DA-R32):

| L_is | Before QPS | After QPS | Δ |
|------|-----------|----------|---|
| 50 | 433 | 506 | +16.8% |
| 150 | 193 | 223 | +15.9% |
| 400 | 69 | 81 | +17.5% |

### CPU Profile Shift

| Category | Before | After | Delta |
|----------|--------|-------|-------|
| EXTENSION | 74.5% | 68.8% | -5.7pp |
| CORE | 21.1% | 25.8% | +4.7pp |
| PG | 3.7% | 4.6% | +0.9pp |

| Subcategory | Before | After | Change |
|-------------|--------|-------|--------|
| search_buffer_prefetch | 28.9% | 0.0% | **ELIMINATED** |
| search_get_neighbors_logic | 7.4% | 19.6% | +12.2pp (absorbed inline prefetch) |
| search_next_results | 17.4% | 22.0% | +4.6pp (inherited batched work) |
| search_buffer_read_data | 12.8% | 15.1% | +2.3pp (relative increase) |

Of the 28.9pp eliminated: ~12pp absorbed into neighbor logic (now includes inline prefetch), ~5pp into next_results, ~12pp is genuine CPU savings (the source of the +16% QPS).

### Impact on HNSW Gap

| Index | Before | After | HNSW | Gap Before | Gap After |
|-------|--------|-------|------|-----------|----------|
| DA-R32 (L=150) | 193 QPS | 223 QPS | 263 QPS | 1.36× | **1.18×** |
| DA-R64 (L=75) | 191 QPS | 225 QPS | 263 QPS | 1.38× | **1.17×** |

---

## 4. Optimization #2 — Pre-allocate Neighbor List Vec [COMPLETED]

**Plan item addressed:** P0 #4 (Pre-allocate Neighbor List Vec, 0.6–0.8% CPU)
**Status:** Completed and benchmarked
**Branch:** `mehmet/prealloc_neigh` (commit `d5e7bd5`), pg_diskann 0.7.0
**Full report:** `benchmark/results_prealloc_v3/report_prealloc_v3.md`

### What Changed

Single-line change — pre-allocate the `Vec` in `PgNeighborAccessor::get_neighbors` with `max_neighbors` capacity to avoid per-call reallocation:

```rust
// Before (main):
let mut vec_neighbors = Vec::new();

// After (prealloc):
let max_neighbors = self.provider.params.orig.max_neighbors as usize;
let mut vec_neighbors = Vec::with_capacity(max_neighbors);
```

### Measured Results

Same-VM A/B comparison on `pg-diskann-vm-d32v6-auseast-2` (Australia East).

| Metric | Change |
|--------|--------|
| Serial QPS (avg across all L_is, both indexes) | **+2.5%** |
| Concurrent QPS @ C=16 (avg) | **+2.3%** |
| Concurrent QPS @ C=32 (avg) | **+2.7%** |
| Build time (avg) | -2.4% |
| Index size | No change |
| Recall | No change (within noise) |

Serial improvement by index (avg across all L_is):

| Index | Serial QPS Change | Best L_is | Best Change |
|-------|--------------------|-----------|-------------|
| diskann_r32 | +2.3% | L=30 | +5.8% |
| diskann_r64 | +2.7% | L=100 | +4.5% |

### CPU Profile Shift

Target category `search_neighbor_list_realloc`:

| Config | Baseline | Prealloc | Reduction |
|--------|----------|----------|-----------|
| diskann_r32_sv150 | 0.94% | 0.68% | -0.26pp |
| diskann_r32_sv400 | 0.81% | 0.61% | -0.20pp |
| diskann_r64_sv75 | 0.53% | 0.48% | -0.05pp |
| diskann_r64_sv200 | 0.66% | 0.40% | -0.26pp |

Top-level CPU categories unchanged (EXTENSION ~70.8% for R32, ~62–64% for R64), confirming this is a small targeted improvement.

### Cumulative Impact on HNSW Gap

| Stage | DA-R32 QPS (L=150) | vs HNSW 263 QPS |
|-------|--------------------|-----------------|
| Baseline (before all opts) | 193 | 1.36× |
| After Opt #1 (batch prefetch) | 223 | 1.18× |
| After Opt #2 (prealloc Vec) | ~229 | **1.15×** |

---

## 5. Remaining Optimizations — Detailed

### P0 #1 — Cache DiskANNIndex Across Scans (SearchScratch Pooling + Tokio Runtime Reuse) [NOT STARTED]

**Target:** 130K–162K page faults per 30s + per-scan Tokio runtime overhead (0.2% CPU)
**Where:** Extension (pg_diskann)
**Effort:** Medium

**Problem:** pg_diskann creates a **new `DiskANNIndex` per scan** in `DiskANNIndexScan::begin()` → `ANNIndexBuilder::build()` → `new_with_current_thread_runtime()`. This recreates the `ObjectPool` each scan, so the pre-allocated `SearchScratch` memory is freed at scan end and re-allocated at the next scan start, causing the 130K–162K minor page faults per 30s. Additionally, each scan creates a new current-thread Tokio runtime via `new_with_current_thread_runtime()` in `diskann-providers`, paying runtime setup/teardown overhead per scan.

**Fix:** Cache the `DiskANNIndex` (which owns both the `ObjectPool<SearchScratch>` and the Tokio runtime) per-connection or per-backend using a thread-local or PG memory context, rather than recreating it per scan. This single change:
1. Enables upstream `SearchScratch` pooling to work across scans, eliminating page faults since memory stays mapped
2. Reuses the Tokio current-thread runtime across scans, eliminating per-scan setup/teardown

**Expected impact:** Eliminate 130K–162K page faults/30s. Estimated +3–5% QPS from reduced kernel overhead (TLB misses, page table walks) and eliminated Tokio runtime churn.

### P0 #3 — Batch ReadBuffer + ReleaseBuffer [NOT STARTED]

**Target:** 15.1% CPU (buffer read) + 4.1% CPU (buffer release) = 19.2% post-prefetch
**Where:** Extension (pg_diskann)
**Effort:** Medium

**Problem:** After the batch prefetch optimization, `ReadBuffer` and `UnlockReleaseBuffer` are still called individually per neighbor via separate Rust→C FFI calls. Each call pays `sigsetjmp` + `check_active_thread` overhead. At ~R neighbors per hop and ~20–40 hops per query, this is thousands of individual FFI crossings.

**Fix:** Extend the C shim to accept a batch of page IDs, perform ReadBuffer for all of them in a single C loop, and return an array of buffer pointers to Rust. Similarly, accumulate buffers to release and call a batch release function. This collapses thousands of FFI calls into a handful per query.

**Expected impact:** +8–10% QPS. This is the same pattern that worked for prefetch (+16%), applied to read and release.

### P1 #6 — Replace SipHash in Extension's Prefetch Dedup HashSet [NOT STARTED]

**Target:** 3.5–4.5% CPU (before prefetch opt); 0.9% CPU (after, due to relative shift)
**Where:** Extension (pg_diskann)
**Effort:** Low

**Problem:** `PgIndexStore::get_neighbors_internal()` creates a `std::collections::HashSet::new()` per call for prefetch block deduplication. This uses `RandomState` (SipHash-1-3) and is not pre-sized, causing per-call allocation and slow hashing across thousands of `get_neighbors` calls per query.

**Fix:** Replace the `std::collections::HashSet` in `get_neighbors_internal()` with a pre-sized `hashbrown::HashSet` (which uses fast `foldhash`), or use a small fixed-size array/bitmap for block dedup since the number of distinct blocks per neighbor list is bounded. Optionally, cache the dedup set across calls to avoid per-call allocation.

**Expected impact:** +1–2% QPS from faster hash operations and eliminated per-call allocation in the hot `get_neighbors` path.

### P1 #8 — C Shim for Full Buffer Loop [PARTIALLY DONE]

**Target:** Residual 56% bufs/ms gap vs HNSW (partially addressed by Opt #1)
**Where:** Extension (pg_diskann)
**Effort:** High

**Problem:** After the batch prefetch optimization, ReadBuffer (15.1%) and ReleaseBuffer (4.1%) still cross FFI individually. The per-buffer throughput improved from 630 bufs/ms but has not yet matched HNSW's 984 bufs/ms.

**Fix:** Extend the C shim to cover the complete buffer lifecycle: prefetch → read → data access → release, all within a single C function call per batch of neighbors. This minimizes FFI crossings to ~1 per hop instead of ~R per hop.

**Expected impact:** +1–2% additional QPS beyond Opt #1 (most of the shim benefit was captured by prefetch batching). The full shim would bring per-buffer throughput closer to 900+ bufs/ms.

### P1 #9 — Eliminate Redundant TOAST Fetch [NOT STARTED]

**Target:** 0.4–1.0% CPU (`reorder_toast_fetch` in PG category)
**Where:** Extension (pg_diskann)
**Effort:** Medium-High

**Problem:** When the `NoQuantizer` path is used (no quantization), pg_diskann still fetches the full vector from the heap for reordering, even though the exact vector was already read from the index during search. This triggers a TOAST decompression path.

**Fix:** Cache the vector data from the index read and skip the heap fetch when NoQuantizer is active.

**Expected impact:** +0.5–1% QPS.

### P2 #10 — Page Layout Co-location [NOT STARTED]

**Target:** Buffer count per query
**Where:** Extension (pg_diskann)
**Effort:** High

**Problem:** HNSW stores vectors and neighbor lists on the same page — 1 buffer read gives both the vector data and the neighbor pointers for a given node. DiskANN stores them on separate pages — 2 buffer reads per hop (one for neighbors, one for vector data). This contributes to the 1.0–1.4× buffer count ratio.

**Fix:** Redesign the page layout to co-locate neighbor lists with their corresponding vectors, similar to HNSW's approach.

**Expected impact:** +15–25% QPS (reduces buffer reads per hop from 2 to 1, cutting buffer manager CPU by ~30%).

### P2 #12 — Async/Deferred Telemetry [NOT STARTED]

**Target:** Tail latency (`teardown_telemetry`, 0.2%)
**Where:** Extension (pg_diskann)
**Effort:** Low

**Problem:** Per-query telemetry is emitted synchronously via `ereport` in the query hot path.

**Fix:** Buffer telemetry events and flush asynchronously (e.g., on a background timer or at scan end).

**Expected impact:** Minimal CPU (0.2%), but may improve P99 tail latency.

---

## 6. Projected Outcome

| Stage | DA-R32 QPS (est.) | vs HNSW 263 QPS | Key Changes |
|-------|-------------------|-----------------|-------------|
| Baseline (before) | 193 | 1.36× slower | — |
| After Opt #1 (batch prefetch) | 223 | 1.18× slower | Prefetch eliminated |
| After Opt #2 (prealloc Vec) | ~229 | 1.15× slower | Neighbor list realloc reduced |
| After all P0 | ~255 | ~1.03× | +Cache DiskANNIndex, +buffer batch |
| After P0+P1 | ~260–270 | ~1.0× (parity) | +Prefetch dedup hash, +C shim full, +TOAST skip |
| After P2 (page layout) | ~310–340 | 1.2–1.3× faster | Co-located pages |

DiskANN has two inherent advantages currently masked by integration overhead: AVX-512 distance computation (18.6% CPU vs pgvector's 24%) and zero TOAST decompression (0% vs pgvector's 11.1%). Once the buffer access overhead is resolved via P0+P1, these advantages surface. P2 page layout optimization would allow DiskANN to surpass HNSW.
