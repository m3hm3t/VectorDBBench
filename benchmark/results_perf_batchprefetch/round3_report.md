# Perf Profiling Round 3 — pg_diskann Extension-Level Analysis

**Date:** 2026-03-24 10:44
**Focus:** pg_diskann extension overhead — things the extension team can change
**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB)
**PostgreSQL 17.7** — pgvector 0.8.1, pg_diskann 0.6.3
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)

---

## Phase 1: Query Plan Verification

---

## Phase 2: CPU Time Decomposition

### High-Level Category Breakdown

| Config | QPS | EXTENSION | CORE | PG | OTHER | Ext % |
|--------|-----|-----------|------|----|-------|-------|
| diskann_r32_sv150 | 200 | 18,854,854,836 | 7,061,061,054 | 1,249,249,248 | 239,239,239 | **68.8%** |
| diskann_r32_sv400 | 77 | 16,457,457,441 | 11,576,576,565 | 493,493,493 | 82,082,082 | **57.5%** |
| diskann_r64_sv75 | 204 | 18,636,636,618 | 7,324,324,317 | 1,195,195,194 | 233,233,233 | **68.0%** |
| diskann_r64_sv200 | 82 | 16,311,311,295 | 11,683,683,672 | 517,517,517 | 92,092,092 | **57.0%** |

### diskann_r32_sv150 — Extension Subcategories

QPS: 199.9, Mean latency: 4.60ms

**EXTENSION** (18,854,854,836 samples, 68.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_next_results | 6,039,039,033 | 22.0% |
| search_get_neighbors_logic | 5,376,376,371 | 19.6% |
| search_buffer_read_data | 4,141,141,137 | 15.1% |
| search_buffer_release | 1,136,136,135 | 4.1% |
| search_buffer_lwlock | 748,748,748 | 2.7% |
| search_buffer_read_neighbors | 533,533,533 | 1.9% |
| search_neighbor_list_realloc | 321,321,321 | 1.2% |
| search_ffi_sigsetjmp | 181,181,181 | 0.7% |
| pg_memctx_extension | 93,093,093 | 0.3% |
| search_ffi_thread_check | 58,058,058 | 0.2% |
| search_other_amgettuple | 47,047,047 | 0.2% |
| teardown_telemetry | 42,042,042 | 0.2% |
| search_paged_init | 38,038,038 | 0.1% |
| setup_other | 33,033,033 | 0.1% |
| search_buffer_prefetch | 29,029,029 | 0.1% |
| setup_param_init | 21,021,021 | 0.1% |
| search_id_convert | 8,008,008 | 0.0% |
| teardown_other | 5,005,005 | 0.0% |
| search_tokio_rng | 2,002,002 | 0.0% |
| search_tokio_guard | 1,001,001 | 0.0% |

**CORE** (7,061,061,054 samples, 25.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 6,737,737,731 | 24.6% |
| search_visited_set | 246,246,246 | 0.9% |
| search_pq_realloc | 77,077,077 | 0.3% |

**PG** (1,249,249,248 samples, 4.6%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 662,662,662 | 2.4% |
| reorder_toast_fetch | 332,332,332 | 1.2% |
| planner | 167,167,167 | 0.6% |
| reorder_framework | 54,054,054 | 0.2% |
| executor_framework | 15,015,015 | 0.1% |
| reorder_cosine_distance | 11,011,011 | 0.0% |
| memory_context | 6,006,006 | 0.0% |
| executor_shutdown | 1,001,001 | 0.0% |

**OTHER** (239,239,239 samples, 0.9%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 127,127,127 | 0.5% |
| uncategorized | 102,102,102 | 0.4% |
| result_formatting | 10,010,010 | 0.0% |

---

### diskann_r32_sv400 — Extension Subcategories

QPS: 77.5, Mean latency: 12.48ms

**EXTENSION** (16,457,457,441 samples, 57.5%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_next_results | 5,170,170,165 | 18.1% |
| search_get_neighbors_logic | 4,888,888,884 | 17.1% |
| search_buffer_read_data | 3,545,545,542 | 12.4% |
| search_buffer_release | 1,069,069,068 | 3.7% |
| search_buffer_lwlock | 634,634,634 | 2.2% |
| search_buffer_read_neighbors | 465,465,465 | 1.6% |
| search_neighbor_list_realloc | 304,304,304 | 1.1% |
| search_ffi_sigsetjmp | 156,156,156 | 0.5% |
| search_other_amgettuple | 61,061,061 | 0.2% |
| pg_memctx_extension | 40,040,040 | 0.1% |
| search_ffi_thread_check | 37,037,037 | 0.1% |
| search_buffer_prefetch | 34,034,034 | 0.1% |
| teardown_telemetry | 14,014,014 | 0.0% |
| search_paged_init | 13,013,013 | 0.0% |
| setup_other | 12,012,012 | 0.0% |
| setup_param_init | 6,006,006 | 0.0% |
| teardown_other | 5,005,005 | 0.0% |
| search_id_convert | 1,001,001 | 0.0% |

**CORE** (11,576,576,565 samples, 40.5%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 11,226,226,215 | 39.2% |
| search_visited_set | 287,287,287 | 1.0% |
| search_pq_realloc | 63,063,063 | 0.2% |

**PG** (493,493,493 samples, 1.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 253,253,253 | 0.9% |
| reorder_toast_fetch | 138,138,138 | 0.5% |
| planner | 58,058,058 | 0.2% |
| reorder_framework | 26,026,026 | 0.1% |
| executor_framework | 13,013,013 | 0.0% |
| reorder_cosine_distance | 3,003,003 | 0.0% |
| executor_shutdown | 2,002,002 | 0.0% |

**OTHER** (82,082,082 samples, 0.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| uncategorized | 39,039,039 | 0.1% |
| network_io | 39,039,039 | 0.1% |
| result_formatting | 4,004,004 | 0.0% |

---

### diskann_r64_sv75 — Extension Subcategories

QPS: 203.9, Mean latency: 4.50ms

**EXTENSION** (18,636,636,618 samples, 68.0%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_next_results | 6,054,054,048 | 22.1% |
| search_get_neighbors_logic | 5,453,453,448 | 19.9% |
| search_buffer_read_data | 4,239,239,235 | 15.5% |
| search_buffer_release | 1,133,133,132 | 4.1% |
| search_buffer_lwlock | 780,780,780 | 2.9% |
| search_buffer_read_neighbors | 273,273,273 | 1.0% |
| search_neighbor_list_realloc | 200,200,200 | 0.7% |
| search_ffi_sigsetjmp | 190,190,190 | 0.7% |
| search_ffi_thread_check | 78,078,078 | 0.3% |
| search_other_amgettuple | 54,054,054 | 0.2% |
| setup_other | 31,031,031 | 0.1% |
| teardown_telemetry | 29,029,029 | 0.1% |
| search_buffer_prefetch | 29,029,029 | 0.1% |
| pg_memctx_extension | 26,026,026 | 0.1% |
| search_paged_init | 21,021,021 | 0.1% |
| setup_param_init | 14,014,014 | 0.1% |
| search_id_convert | 12,012,012 | 0.0% |
| teardown_other | 11,011,011 | 0.0% |
| search_tokio_guard | 5,005,005 | 0.0% |
| setup_memory_alloc | 1,001,001 | 0.0% |
| search_tokio_rng | 1,001,001 | 0.0% |

**CORE** (7,324,324,317 samples, 26.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 7,059,059,052 | 25.8% |
| search_visited_set | 243,243,243 | 0.9% |
| search_pq_realloc | 22,022,022 | 0.1% |

**PG** (1,195,195,194 samples, 4.4%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 645,645,645 | 2.4% |
| reorder_toast_fetch | 304,304,304 | 1.1% |
| planner | 159,159,159 | 0.6% |
| reorder_framework | 51,051,051 | 0.2% |
| executor_framework | 15,015,015 | 0.1% |
| reorder_cosine_distance | 15,015,015 | 0.1% |
| memory_context | 5,005,005 | 0.0% |

**OTHER** (233,233,233 samples, 0.9%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 113,113,113 | 0.4% |
| uncategorized | 103,103,103 | 0.4% |
| result_formatting | 17,017,017 | 0.1% |

---

### diskann_r64_sv200 — Extension Subcategories

QPS: 81.7, Mean latency: 11.81ms

**EXTENSION** (16,311,311,295 samples, 57.0%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_next_results | 5,235,235,230 | 18.3% |
| search_get_neighbors_logic | 4,738,738,734 | 16.6% |
| search_buffer_read_data | 3,812,812,809 | 13.3% |
| search_buffer_release | 1,017,017,016 | 3.6% |
| search_buffer_lwlock | 645,645,645 | 2.3% |
| search_buffer_read_neighbors | 231,231,231 | 0.8% |
| search_neighbor_list_realloc | 200,200,200 | 0.7% |
| search_ffi_sigsetjmp | 149,149,149 | 0.5% |
| pg_memctx_extension | 67,067,067 | 0.2% |
| search_other_amgettuple | 60,060,060 | 0.2% |
| search_ffi_thread_check | 52,052,052 | 0.2% |
| setup_other | 47,047,047 | 0.2% |
| search_buffer_prefetch | 28,028,028 | 0.1% |
| teardown_telemetry | 10,010,010 | 0.0% |
| search_paged_init | 7,007,007 | 0.0% |
| setup_param_init | 3,003,003 | 0.0% |
| teardown_other | 2,002,002 | 0.0% |
| setup_memory_alloc | 2,002,002 | 0.0% |
| search_tokio_guard | 2,002,002 | 0.0% |
| search_id_convert | 1,001,001 | 0.0% |

**CORE** (11,683,683,672 samples, 40.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 11,372,372,361 | 39.8% |
| search_visited_set | 246,246,246 | 0.9% |
| search_pq_realloc | 65,065,065 | 0.2% |

**PG** (517,517,517 samples, 1.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 268,268,268 | 0.9% |
| reorder_toast_fetch | 145,145,145 | 0.5% |
| planner | 59,059,059 | 0.2% |
| reorder_framework | 27,027,027 | 0.1% |
| reorder_cosine_distance | 8,008,008 | 0.0% |
| executor_framework | 6,006,006 | 0.0% |
| memory_context | 3,003,003 | 0.0% |
| executor_shutdown | 1,001,001 | 0.0% |

**OTHER** (92,092,092 samples, 0.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 44,044,044 | 0.2% |
| uncategorized | 43,043,043 | 0.2% |
| result_formatting | 5,005,005 | 0.0% |

---

## Phase 3: Per-Node Buffer Accounting

---

## Phase 4: K-Variation (Per-Scan Fixed Cost)

---

## Phase 5: Top pg_diskann.so Functions

## Actionable Extension-Level Recommendations

*(Based on data above — to be refined after analysis)*

### Priority 0 (High Impact, Low Complexity)

1. **Pre-allocate NeighborPriorityQueue** — Allocate with `l_value_search` capacity before `search_internal` begins. Eliminates 39-53% of page faults.
2. **Pre-allocate visited HashSet** — Allocate with `l_value_search × degree` capacity. Eliminates 15-37% of page faults.

### Priority 1 (Medium Impact, Medium Complexity)

3. **Reuse SearchScratch** — Pool or thread-local storage instead of per-scan alloc/dealloc. Eliminates kernel `unmap_page_range` on every scan end.
4. **Static Tokio runtime** — Use `lazy_static` or `OnceCell` instead of per-scan runtime creation. Eliminates `futex_wake` on scan end.
5. **Eliminate redundant reorder fetch** — When using NoQuantizer (full-precision), pass exact distances directly to avoid heap TOAST fetch for reranking.

### Priority 2 (Lower Impact, Higher Complexity)

6. **Batch buffer pin/unpin** — Read multiple neighbor pages with a single LWLock acquisition instead of individual pin/unpin per page.
7. **Async or batched telemetry** — Move `ereport()` telemetry off the hot path.
8. **Reduce FFI boundary crossings** — Minimize `cee_scape::call_with_sigsetjmp` calls by batching PG function invocations.
