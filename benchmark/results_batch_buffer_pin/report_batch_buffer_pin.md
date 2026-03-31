# Pinned Buffer Cache — Benchmark Report

**Date:** March 28, 2026
**Baseline:** `main` branch (same VM)

## Test Setup

| Item | Value |
|------|-------|
| VM | `pg-diskann-vm-d32v6-auseast-2` (Standard_D32s_v6, 32 vCPU, 128 GB) |
| Region | Australia East |
| CPU | Intel Xeon Platinum 8573C |
| PostgreSQL | 17.7 (pgenv) |
| pg_diskann | 0.7.0 |
| pgvector | 0.8.1 |
| Dataset | Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10) |
| Runs per point | 5 (median taken) |
| Baseline branch | `main` |
| Optimized branch | `mehmet/batch_buffer_pin` (commit `477b8b3`) |

**A/B comparison** — baseline run on the same VM with identical
PG configuration. Indexes dropped and rebuilt fresh for the branch run.

## Change Under Test

Adds a per-scan FIFO buffer cache (`BufferCache`) that keeps recently-read index
pages pinned in `shared_buffers` between accesses. On cache hit, converts expensive
`ReadBuffer` hash lookups (`hash_search_with_hash_value` + `PinBuffer`) into cheap
`IncrBufferRefCount` atomic increments.

- **GUC:** `diskann.enable_buffer_cache = on` (default)
- **GUC:** `diskann.buffer_cache_size = 64` (default, = 512KB of pinned pages)
- Cache is per-scan, FIFO eviction, HashMap<BlockNumber, Buffer> + VecDeque
- Applied to all 4 hot read paths: `get_vector`, `get_neighbors`, `get_ctid`, `is_deleted`

## Index Build Times

| Index | Baseline | Buffer Cache | Change |
|-------|-----------------|--------------|--------|
| diskann_r32 | 259.8s | 334.5s | +28.7% |
| diskann_r64 | 417.8s | 520.6s | +24.6% |

## Serial Query Performance (single-threaded)

### diskann_r32

| l_value_is | Base QPS | Opt QPS | Change | Base R@10 | Opt R@10 | Base P50 | Opt P50 |
|------------|----------|---------|--------|-----------|----------|----------|---------|
| 10 | 826.3 | 642.1 | **−22.3%** | 0.8900 | 0.8924 | 1.17ms | 1.50ms |
| 20 | 658.1 | 516.3 | **−21.5%** | 0.9274 | 0.9288 | 1.49ms | 1.89ms |
| 30 | 555.1 | 431.4 | **−22.3%** | 0.9464 | 0.9479 | 1.78ms | 2.29ms |
| 50 | 422.3 | 327.1 | **−22.5%** | 0.9657 | 0.9661 | 2.37ms | 3.05ms |
| 75 | 325.2 | 249.8 | **−23.2%** | 0.9772 | 0.9764 | 3.09ms | 4.04ms |
| 100 | 263.9 | 201.0 | **−23.8%** | 0.9830 | 0.9833 | 3.82ms | 5.00ms |
| 150 | 185.3 | 145.1 | **−21.7%** | 0.9886 | 0.9888 | 5.44ms | 6.99ms |
| 200 | 143.7 | 112.0 | **−22.1%** | 0.9916 | 0.9914 | 7.04ms | 9.02ms |
| 300 | 93.3 | 74.3 | **−20.4%** | 0.9943 | 0.9942 | 10.84ms | 13.60ms |
| 400 | 67.2 | 54.1 | **−19.5%** | 0.9953 | 0.9949 | 15.03ms | 18.75ms |
| **Average** | | | **−21.9%** | | | | |

### diskann_r64

| l_value_is | Base QPS | Opt QPS | Change | Base R@10 | Opt R@10 | Base P50 | Opt P50 |
|------------|----------|---------|--------|-----------|----------|----------|---------|
| 10 | 528.4 | 423.8 | **−19.8%** | 0.9477 | 0.9425 | 1.86ms | 2.32ms |
| 20 | 414.0 | 328.3 | **−20.7%** | 0.9716 | 0.9690 | 2.39ms | 3.02ms |
| 30 | 342.3 | 269.8 | **−21.2%** | 0.9820 | 0.9811 | 2.90ms | 3.66ms |
| 50 | 250.4 | 198.0 | **−20.9%** | 0.9895 | 0.9885 | 3.99ms | 5.04ms |
| 75 | 185.5 | 147.1 | **−20.7%** | 0.9920 | 0.9918 | 5.40ms | 6.82ms |
| 100 | 145.5 | 115.4 | **−20.7%** | 0.9933 | 0.9930 | 6.84ms | 8.66ms |
| 150 | 97.3 | 78.5 | **−19.3%** | 0.9964 | 0.9964 | 10.23ms | 12.73ms |
| 200 | 72.6 | 58.8 | **−19.0%** | 0.9971 | 0.9971 | 13.76ms | 17.03ms |
| 300 | 45.1 | 37.5 | **−16.9%** | 0.9986 | 0.9986 | 22.17ms | 26.97ms |
| 400 | 31.8 | 26.5 | **−16.7%** | 0.9988 | 0.9989 | 31.55ms | 38.05ms |
| **Average** | | | **−19.6%** | | | | |

## Concurrent Query Performance

### diskann_r32 — C=16

| l_value_is | Base QPS | Opt QPS | Change |
|------------|----------|---------|--------|
| 10 | 10,318 | 8,780 | −14.9% |
| 20 | 9,268 | 7,300 | −21.2% |
| 30 | 8,074 | 6,249 | −22.6% |
| 50 | 6,242 | 4,774 | −23.5% |
| 75 | 4,806 | 3,667 | −23.7% |
| 100 | 3,886 | 2,968 | −23.6% |
| 150 | 2,818 | 2,154 | −23.6% |
| 200 | 2,180 | 1,672 | −23.3% |
| 300 | 1,463 | 1,137 | −22.3% |
| 400 | 1,053 | 835 | −20.7% |
| **Average** | | | **−21.9%** |

### diskann_r32 — C=32

| l_value_is | Base QPS | Opt QPS | Change |
|------------|----------|---------|--------|
| 10 | 10,295 | 10,298 | +0.0% |
| 20 | 10,402 | 8,934 | −14.1% |
| 30 | 10,030 | 7,740 | −22.8% |
| 50 | 7,966 | 6,614 | −17.0% |
| 75 | 6,936 | 5,667 | −18.3% |
| 100 | 5,932 | 4,791 | −19.2% |
| 150 | 4,611 | 3,486 | −24.4% |
| 200 | 3,435 | 2,625 | −23.6% |
| 300 | 2,234 | 1,751 | −21.6% |
| 400 | 1,551 | 1,235 | −20.4% |
| **Average** | | | **−18.1%** |

### diskann_r64 — C=16

| l_value_is | Base QPS | Opt QPS | Change |
|------------|----------|---------|--------|
| 10 | 7,713 | 6,220 | −19.4% |
| 20 | 6,159 | 4,903 | −20.4% |
| 30 | 5,094 | 4,034 | −20.8% |
| 50 | 3,783 | 2,972 | −21.5% |
| 75 | 2,834 | 2,215 | −21.8% |
| 100 | 2,253 | 1,773 | −21.3% |
| 150 | 1,535 | 1,218 | −20.7% |
| 200 | 1,124 | 909 | −19.1% |
| 300 | 712 | 583 | −18.1% |
| 400 | 495 | 416 | −15.9% |
| **Average** | | | **−19.9%** |

### diskann_r64 — C=32

| l_value_is | Base QPS | Opt QPS | Change |
|------------|----------|---------|--------|
| 10 | 9,638 | 7,852 | −18.5% |
| 20 | 8,114 | 6,750 | −16.8% |
| 30 | 7,069 | 6,057 | −14.3% |
| 50 | 5,839 | 4,774 | −18.2% |
| 75 | 4,566 | 3,567 | −21.9% |
| 100 | 3,448 | 2,734 | −20.7% |
| 150 | 2,301 | 1,834 | −20.3% |
| 200 | 1,601 | 1,324 | −17.3% |
| 300 | 977 | 825 | −15.6% |
| 400 | 662 | 560 | −15.4% |
| **Average** | | | **−17.9%** |

## CPU Profiling — Category Comparison

The buffer cache targets `search_buffer_read_data` (ReadBuffer hash lookups).
A new `search_buffer_bookkeeping` category appears in the optimized branch —
this is the buffer cache's HashMap lookup + FIFO management overhead.

### diskann_r32_sv150

| Category | Baseline | Buffer Cache | Δpp |
|----------|----------|--------------|-----|
| **EXTENSION** | 70.8% | 70.5% | -0.3 |
| **CORE** | 24.4% | 25.4% | +1.0 |
| **PG** | 4.0% | 3.5% | -0.6 |
| **OTHER** | 0.7% | 0.6% | -0.1 |

| Extension Subcategory | Baseline | Buffer Cache | Δpp |
|----------------------|----------|--------------|-----|
| search_buffer_prefetch | 23.7% | 22.9% | -0.7 |
| search_next_results | 18.1% | 14.4% | -3.7 |
| search_buffer_read_data | 13.2% | 13.8% | +0.6 |
| search_get_neighbors_logic | 7.1% | 6.1% | -1.1 |
| search_ffi_sigsetjmp | 0.7% | 4.3% | +3.6 |
| search_buffer_release | 3.7% | 2.5% | -1.3 |
| search_buffer_bookkeeping | 0.0% | 2.5% | +2.5 |
| search_buffer_read_neighbors | 1.3% | 1.4% | +0.0 |
| search_buffer_lwlock | 1.0% | 0.6% | -0.4 |
| search_neighbor_list_realloc | 0.9% | 0.8% | -0.1 |
| search_ffi_thread_check | 0.3% | 0.4% | +0.1 |
| pg_memctx_extension | 0.2% | 0.3% | +0.0 |
| search_other_amgettuple | 0.1% | 0.1% | -0.0 |

### diskann_r32_sv400

| Category | Baseline | Buffer Cache | Δpp |
|----------|----------|--------------|-----|
| **EXTENSION** | 62.3% | 62.8% | +0.5 |
| **CORE** | 35.8% | 35.3% | -0.6 |
| **PG** | 1.6% | 1.5% | -0.0 |
| **OTHER** | 0.3% | 0.4% | +0.1 |

| Extension Subcategory | Baseline | Buffer Cache | Δpp |
|----------------------|----------|--------------|-----|
| search_buffer_prefetch | 22.2% | 21.9% | -0.3 |
| search_next_results | 14.9% | 12.6% | -2.3 |
| search_buffer_read_data | 11.6% | 11.4% | -0.1 |
| search_get_neighbors_logic | 6.3% | 5.6% | -0.7 |
| search_ffi_sigsetjmp | 0.5% | 3.6% | +3.1 |
| search_buffer_release | 3.2% | 2.3% | -0.9 |
| search_buffer_bookkeeping | 0.0% | 2.1% | +2.1 |
| search_buffer_read_neighbors | 1.4% | 1.2% | -0.1 |
| search_neighbor_list_realloc | 0.8% | 0.6% | -0.3 |
| search_buffer_lwlock | 0.7% | 0.5% | -0.2 |
| search_ffi_thread_check | 0.3% | 0.4% | +0.1 |
| pg_memctx_extension | 0.2% | 0.2% | +0.0 |
| search_other_amgettuple | 0.1% | 0.1% | +0.0 |

### diskann_r64_sv75

| Category | Baseline | Buffer Cache | Δpp |
|----------|----------|--------------|-----|
| **EXTENSION** | 73.1% | 71.4% | -1.8 |
| **CORE** | 22.3% | 24.7% | +2.4 |
| **PG** | 3.9% | 3.2% | -0.7 |
| **OTHER** | 0.7% | 0.7% | +0.0 |

| Extension Subcategory | Baseline | Buffer Cache | Δpp |
|----------------------|----------|--------------|-----|
| search_buffer_prefetch | 26.3% | 24.1% | -2.2 |
| search_next_results | 18.8% | 14.8% | -4.1 |
| search_buffer_read_data | 13.2% | 14.3% | +1.1 |
| search_get_neighbors_logic | 6.9% | 5.8% | -1.1 |
| search_ffi_sigsetjmp | 0.7% | 4.2% | +3.4 |
| search_buffer_release | 3.4% | 2.4% | -1.0 |
| search_buffer_bookkeeping | 0.0% | 2.7% | +2.7 |
| search_buffer_lwlock | 0.9% | 0.7% | -0.3 |
| search_buffer_read_neighbors | 0.9% | 0.7% | -0.2 |
| search_neighbor_list_realloc | 0.5% | 0.5% | +0.0 |
| search_ffi_thread_check | 0.3% | 0.3% | -0.0 |
| search_other_amgettuple | 0.3% | 0.2% | -0.1 |
| search_paged_init | 0.2% | 0.1% | -0.0 |
| pg_memctx_extension | 0.1% | 0.1% | +0.0 |
| setup_other | 0.1% | 0.1% | -0.0 |

### diskann_r64_sv200

| Category | Baseline | Buffer Cache | Δpp |
|----------|----------|--------------|-----|
| **EXTENSION** | 64.2% | 63.5% | -0.7 |
| **CORE** | 33.9% | 34.4% | +0.5 |
| **PG** | 1.6% | 1.7% | +0.1 |
| **OTHER** | 0.3% | 0.4% | +0.1 |

| Extension Subcategory | Baseline | Buffer Cache | Δpp |
|----------------------|----------|--------------|-----|
| search_buffer_prefetch | 24.4% | 22.7% | -1.7 |
| search_next_results | 15.7% | 13.1% | -2.6 |
| search_buffer_read_data | 11.4% | 11.8% | +0.4 |
| search_get_neighbors_logic | 6.0% | 5.1% | -1.0 |
| search_ffi_sigsetjmp | 0.5% | 3.5% | +3.0 |
| search_buffer_release | 3.0% | 2.2% | -0.8 |
| search_buffer_bookkeeping | 0.0% | 2.2% | +2.2 |
| search_buffer_read_neighbors | 0.8% | 0.7% | -0.1 |
| search_buffer_lwlock | 0.7% | 0.6% | -0.2 |
| search_neighbor_list_realloc | 0.7% | 0.5% | -0.2 |
| search_ffi_thread_check | 0.3% | 0.4% | +0.1 |
| pg_memctx_extension | 0.1% | 0.3% | +0.2 |
| search_other_amgettuple | 0.2% | 0.2% | -0.0 |
| setup_other | 0.2% | 0.1% | -0.0 |

## Summary

| Metric | Change |
|--------|--------|
| Serial QPS R32 (avg) | **−21.9%** |
| Serial QPS R64 (avg) | **−19.6%** |
| Concurrent QPS R32 @ C=16 (avg) | **−21.9%** |
| Concurrent QPS R32 @ C=32 (avg) | **−18.1%** |
| Concurrent QPS R64 @ C=16 (avg) | **−19.9%** |
| Concurrent QPS R64 @ C=32 (avg) | **−17.9%** |
| Build time (avg) | **+26.7%** |
| Index size | No change |
| Recall | Slightly higher (different index build randomness) |

## Root Cause Analysis

The buffer cache optimization produces a **significant regression** (~20% slower). Key observations from the CPU profiling:

1. **`search_buffer_read_data` did NOT decrease:** 13.2% → 13.8% (+0.6pp).
   The cache is not achieving sufficient hit rate to reduce ReadBuffer calls.

2. **New `search_buffer_bookkeeping` overhead:** 0.0% → 2.5% (+2.5pp).
   The HashMap lookup + FIFO management in the cache adds overhead without offsetting it.

3. **`search_ffi_sigsetjmp` increased significantly:** 0.7% → 4.3% (+3.6pp).
   The cache path adds extra FFI boundary crossings (`IncrBufferRefCount`, `LockBuffer`,
   `ReleaseBuffer` for evictions) — each through `cee_scape::call_with_sigsetjmp`.

4. **Build times regressed ~27%:** The buffer cache is active during index builds too,
   adding overhead to every page access during construction — a pure penalty since
   build accesses are sequential and rarely revisit pages.

## Why the Cache Doesn't Help

The fundamental issue is that **DiskANN's graph traversal has poor page locality**.
With 1M vectors across ~520K index pages, the 64-entry FIFO cache (0.01% of pages)
has a near-zero hit rate. The graph walk visits nodes in priority-queue order, which
spans the entire index. Each buffer access still goes through `ReadBuffer` on the
miss path, PLUS incurs the extra `IncrBufferRefCount` + HashMap overhead.

For the cache to be effective, it would need either:
- **Much larger capacity** (thousands of entries) to cover the working set
- **Better locality** (accessing the same pages repeatedly within a single query)
- **LRU instead of FIFO** to retain frequently-accessed pages (e.g., graph hubs)

**Recommendation:** Revert this optimization. The per-access overhead of the
HashMap lookup + extra `IncrBufferRefCount` + FIFO management exceeds any savings
from cache hits at the current cache size and access pattern.
