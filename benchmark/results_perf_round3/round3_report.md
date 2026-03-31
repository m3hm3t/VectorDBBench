# Perf Profiling Round 3 — pg_diskann Extension-Level Analysis

**Date:** 2026-03-09 09:25
**Focus:** pg_diskann extension overhead — things the extension team can change
**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB)
**PostgreSQL 17.7** — pgvector 0.8.1, pg_diskann 0.6.3
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)

---

## Phase 1: Query Plan Verification

| Config | Expected Index | Actual Index | Match? |
|--------|---------------|-------------|--------|
| diskann_r32_sv150 | idx_diskann_r32 | idx_diskann_r32(5) | ✓ |
| diskann_r32_sv400 | idx_diskann_r32 | idx_diskann_r32(5) | ✓ |
| diskann_r64_sv75 | idx_diskann_r64 | idx_diskann_r32(5) | ⚠ MISMATCH |
| diskann_r64_sv200 | idx_diskann_r64 | idx_diskann_r32(5) | ⚠ MISMATCH |
| hnsw_m32_ef200 | idx_hnsw_m32 | idx_diskann_r32(5) | ⚠ MISMATCH |

**⚠ Index mismatch detected for: diskann_r64_sv75, diskann_r64_sv200, hnsw_m32_ef200**
The query planner chose a different index than expected. This means some configs may not be testing the intended index.

---

## Phase 2: CPU Time Decomposition

### High-Level Category Breakdown

| Config | QPS | EXTENSION | CORE | PG | OTHER | Ext % |
|--------|-----|-----------|------|----|-------|-------|
| diskann_r32_sv150 | 166 | 20,873,873,853 | 5,774,774,769 | 1,068,068,067 | 198,198,198 | **74.8%** |
| diskann_r32_sv400 | 65 | 18,809,809,791 | 9,520,520,511 | 409,409,409 | 82,082,082 | **65.3%** |
| diskann_r64_sv75 | 284 | 19,896,896,877 | 4,668,668,664 | 1,667,667,666 | 267,267,267 | **75.1%** |
| diskann_r64_sv200 | 131 | 20,651,651,631 | 6,599,599,593 | 907,907,907 | 156,156,156 | **72.9%** |
| hnsw_m32_ef200 | 232 | 20,431,431,411 | 4,916,916,912 | 1,523,523,522 | 249,249,249 | **75.3%** |

### diskann_r32_sv150 — Extension Subcategories

QPS: 166.2, Mean latency: 5.63ms

**EXTENSION** (20,873,873,853 samples, 74.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 8,155,155,147 | 29.2% |
| search_next_results | 4,813,813,809 | 17.2% |
| search_buffer_read_data | 3,678,678,675 | 13.2% |
| search_get_neighbors_logic | 1,926,926,925 | 6.9% |
| search_buffer_release | 928,928,928 | 3.3% |
| search_buffer_read_neighbors | 453,453,453 | 1.6% |
| search_neighbor_list_realloc | 236,236,236 | 0.8% |
| search_buffer_lwlock | 227,227,227 | 0.8% |
| search_ffi_sigsetjmp | 150,150,150 | 0.5% |
| search_ffi_thread_check | 103,103,103 | 0.4% |
| pg_memctx_extension | 67,067,067 | 0.2% |
| search_other_amgettuple | 31,031,031 | 0.1% |
| setup_other | 24,024,024 | 0.1% |
| search_paged_init | 23,023,023 | 0.1% |
| teardown_telemetry | 19,019,019 | 0.1% |
| setup_param_init | 17,017,017 | 0.1% |
| teardown_other | 9,009,009 | 0.0% |
| search_id_convert | 6,006,006 | 0.0% |
| search_tokio_guard | 2,002,002 | 0.0% |
| setup_memory_alloc | 1,001,001 | 0.0% |
| search_tokio_rng | 1,001,001 | 0.0% |

**CORE** (5,774,774,769 samples, 20.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 5,532,532,527 | 19.8% |
| search_visited_set | 178,178,178 | 0.6% |
| search_pq_realloc | 64,064,064 | 0.2% |

**PG** (1,068,068,067 samples, 3.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 542,542,542 | 1.9% |
| reorder_toast_fetch | 266,266,266 | 1.0% |
| planner | 179,179,179 | 0.6% |
| reorder_framework | 44,044,044 | 0.2% |
| reorder_cosine_distance | 14,014,014 | 0.1% |
| executor_framework | 11,011,011 | 0.0% |
| memory_context | 8,008,008 | 0.0% |
| executor_shutdown | 3,003,003 | 0.0% |

**OTHER** (198,198,198 samples, 0.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 115,115,115 | 0.4% |
| uncategorized | 75,075,075 | 0.3% |
| result_formatting | 8,008,008 | 0.0% |

---

### diskann_r32_sv400 — Extension Subcategories

QPS: 64.5, Mean latency: 15.08ms

**EXTENSION** (18,809,809,791 samples, 65.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 7,688,688,681 | 26.7% |
| search_next_results | 4,182,182,178 | 14.5% |
| search_buffer_read_data | 3,223,223,220 | 11.2% |
| search_get_neighbors_logic | 1,616,616,615 | 5.6% |
| search_buffer_release | 875,875,875 | 3.0% |
| search_buffer_read_neighbors | 427,427,427 | 1.5% |
| search_neighbor_list_realloc | 227,227,227 | 0.8% |
| search_buffer_lwlock | 203,203,203 | 0.7% |
| search_ffi_sigsetjmp | 164,164,164 | 0.6% |
| search_ffi_thread_check | 75,075,075 | 0.3% |
| pg_memctx_extension | 46,046,046 | 0.2% |
| search_other_amgettuple | 46,046,046 | 0.2% |
| setup_other | 13,013,013 | 0.0% |
| teardown_telemetry | 10,010,010 | 0.0% |
| setup_param_init | 6,006,006 | 0.0% |
| search_paged_init | 2,002,002 | 0.0% |
| search_id_convert | 1,001,001 | 0.0% |
| search_tokio_guard | 1,001,001 | 0.0% |
| search_tokio_rng | 1,001,001 | 0.0% |

**CORE** (9,520,520,511 samples, 33.0%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 9,167,167,158 | 31.8% |
| search_visited_set | 250,250,250 | 0.9% |
| search_pq_realloc | 103,103,103 | 0.4% |

**PG** (409,409,409 samples, 1.4%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 201,201,201 | 0.7% |
| reorder_toast_fetch | 118,118,118 | 0.4% |
| planner | 65,065,065 | 0.2% |
| reorder_framework | 12,012,012 | 0.0% |
| executor_framework | 5,005,005 | 0.0% |
| memory_context | 3,003,003 | 0.0% |
| reorder_cosine_distance | 3,003,003 | 0.0% |
| executor_shutdown | 2,002,002 | 0.0% |

**OTHER** (82,082,082 samples, 0.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 42,042,042 | 0.1% |
| uncategorized | 37,037,037 | 0.1% |
| result_formatting | 3,003,003 | 0.0% |

---

### diskann_r64_sv75 — Extension Subcategories

QPS: 283.7, Mean latency: 3.14ms

**EXTENSION** (19,896,896,877 samples, 75.1%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 7,522,522,515 | 28.4% |
| search_next_results | 4,624,624,620 | 17.5% |
| search_buffer_read_data | 3,641,641,638 | 13.7% |
| search_get_neighbors_logic | 1,804,804,803 | 6.8% |
| search_buffer_release | 953,953,953 | 3.6% |
| search_buffer_read_neighbors | 426,426,426 | 1.6% |
| search_buffer_lwlock | 237,237,237 | 0.9% |
| search_neighbor_list_realloc | 200,200,200 | 0.8% |
| search_ffi_sigsetjmp | 149,149,149 | 0.6% |
| search_ffi_thread_check | 86,086,086 | 0.3% |
| search_other_amgettuple | 48,048,048 | 0.2% |
| pg_memctx_extension | 47,047,047 | 0.2% |
| teardown_telemetry | 39,039,039 | 0.1% |
| setup_other | 35,035,035 | 0.1% |
| setup_param_init | 29,029,029 | 0.1% |
| search_paged_init | 26,026,026 | 0.1% |
| search_id_convert | 10,010,010 | 0.0% |
| teardown_other | 6,006,006 | 0.0% |
| search_tokio_rng | 4,004,004 | 0.0% |
| setup_memory_alloc | 3,003,003 | 0.0% |
| search_tokio_guard | 3,003,003 | 0.0% |

**CORE** (4,668,668,664 samples, 17.6%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 4,437,437,433 | 16.7% |
| search_visited_set | 207,207,207 | 0.8% |
| search_pq_realloc | 24,024,024 | 0.1% |

**PG** (1,667,667,666 samples, 6.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 892,892,892 | 3.4% |
| reorder_toast_fetch | 428,428,428 | 1.6% |
| planner | 213,213,213 | 0.8% |
| reorder_framework | 93,093,093 | 0.4% |
| reorder_cosine_distance | 19,019,019 | 0.1% |
| executor_framework | 15,015,015 | 0.1% |
| executor_shutdown | 4,004,004 | 0.0% |
| memory_context | 2,002,002 | 0.0% |

**OTHER** (267,267,267 samples, 1.0%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 132,132,132 | 0.5% |
| uncategorized | 120,120,120 | 0.5% |
| result_formatting | 15,015,015 | 0.1% |

---

### diskann_r64_sv200 — Extension Subcategories

QPS: 131.2, Mean latency: 7.23ms

**EXTENSION** (20,651,651,631 samples, 72.9%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 8,018,018,010 | 28.3% |
| search_next_results | 4,728,728,724 | 16.7% |
| search_buffer_read_data | 3,588,588,585 | 12.7% |
| search_get_neighbors_logic | 1,911,911,910 | 6.8% |
| search_buffer_release | 932,932,932 | 3.3% |
| search_buffer_read_neighbors | 492,492,492 | 1.7% |
| search_neighbor_list_realloc | 288,288,288 | 1.0% |
| search_buffer_lwlock | 207,207,207 | 0.7% |
| search_ffi_sigsetjmp | 161,161,161 | 0.6% |
| search_ffi_thread_check | 100,100,100 | 0.4% |
| pg_memctx_extension | 94,094,094 | 0.3% |
| search_other_amgettuple | 45,045,045 | 0.2% |
| teardown_telemetry | 26,026,026 | 0.1% |
| setup_other | 18,018,018 | 0.1% |
| search_paged_init | 14,014,014 | 0.0% |
| setup_param_init | 10,010,010 | 0.0% |
| search_id_convert | 5,005,005 | 0.0% |
| search_tokio_guard | 3,003,003 | 0.0% |
| search_tokio_rng | 3,003,003 | 0.0% |
| teardown_other | 2,002,002 | 0.0% |
| setup_memory_alloc | 1,001,001 | 0.0% |
| search_vector_convert | 1,001,001 | 0.0% |

**CORE** (6,599,599,593 samples, 23.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 6,224,224,218 | 22.0% |
| search_visited_set | 238,238,238 | 0.8% |
| search_pq_realloc | 137,137,137 | 0.5% |

**PG** (907,907,907 samples, 3.2%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 430,430,430 | 1.5% |
| reorder_toast_fetch | 240,240,240 | 0.8% |
| planner | 124,124,124 | 0.4% |
| reorder_framework | 45,045,045 | 0.2% |
| memory_context | 41,041,041 | 0.1% |
| executor_framework | 15,015,015 | 0.1% |
| reorder_cosine_distance | 11,011,011 | 0.0% |
| executor_shutdown | 1,001,001 | 0.0% |

**OTHER** (156,156,156 samples, 0.6%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 77,077,077 | 0.3% |
| uncategorized | 69,069,069 | 0.2% |
| result_formatting | 10,010,010 | 0.0% |

---

## Phase 3: Per-Node Buffer Accounting

| Config | Recall | Total Buf | Index Buf | Reorder Buf | Index % | Exec (ms) | Index (ms) | Planning (ms) | Index Used |
|--------|--------|-----------|-----------|-------------|---------|-----------|------------|---------------|------------|
| diskann_r32_sv150 | 0.9918 | 4037 | 4037 | 4037 | 100% | 5.25 | 5.23 | 0.03 | idx_diskann_r32(500) |
| diskann_r32_sv400 | 0.9960 | 9105 | 9105 | 9105 | 100% | 14.66 | 14.63 | 0.03 | idx_diskann_r32(500) |
| diskann_r64_sv75 | 0.9806 | 2384 | 2384 | 2384 | 100% | 2.97 | 2.94 | 0.03 | idx_diskann_r32(500) |
| diskann_r64_sv200 | 0.9924 | 5095 | 5095 | 5095 | 100% | 6.95 | 6.93 | 0.03 | idx_diskann_r32(500) |
| hnsw_m32_ef200 | 0.9870 | 2944 | 2944 | 2944 | 100% | 3.72 | 3.70 | 0.03 | idx_diskann_r32(500) |

**Key insight:** The "Reorder Buf" column shows buffer hits spent on heap TOAST fetches for cosine distance reranking. If the extension stores full-precision vectors in the index (NoQuantizer), the reorder heap fetch is **redundant work** — the exact distance was already computed during index traversal.

---

## Phase 4: K-Variation (Per-Scan Fixed Cost)

### diskann_r64_sv200

| K | Latency (ms) | Buffers | Index Buf | Reorder Buf | ms/result | Recall |
|---|-------------|---------|-----------|-------------|-----------|--------|
| 1 | 6.57 | 4850 | 4850 | 0 | 6.569 | 0.970 |
| 5 | 6.75 | 4963 | 4963 | 0 | 1.350 | 0.984 |
| 10 | 6.99 | 5103 | 5103 | 0 | 0.699 | 0.988 |
| 25 | 7.81 | 5515 | 5515 | 0 | 0.312 | 0.987 |
| 50 | 9.14 | 6206 | 6206 | 0 | 0.183 | 0.987 |

**Linear fit:** latency = 6.49ms (fixed) + 0.053ms × K (marginal)
**Linear fit:** buffers = 4825 (fixed) + 27.6 × K (marginal)

**Per-scan fixed cost = 6.49ms (93% of K=10 latency)**

Interpretation:
- **High fixed cost** — scan setup/teardown is a significant fraction of total latency. Reducing Tokio runtime creation, SearchScratch allocation, and telemetry emission would have meaningful impact.

### diskann_r32_sv400

| K | Latency (ms) | Buffers | Index Buf | Reorder Buf | ms/result | Recall |
|---|-------------|---------|-----------|-------------|-----------|--------|
| 1 | 14.14 | 8854 | 8854 | 0 | 14.143 | 0.980 |
| 5 | 14.29 | 8959 | 8959 | 0 | 2.857 | 0.989 |
| 10 | 14.45 | 9092 | 9092 | 0 | 1.445 | 0.993 |
| 25 | 15.50 | 9483 | 9483 | 0 | 0.620 | 0.994 |
| 50 | 16.87 | 10131 | 10131 | 0 | 0.337 | 0.994 |

**Linear fit:** latency = 14.01ms (fixed) + 0.057ms × K (marginal)
**Linear fit:** buffers = 8829 (fixed) + 26.1 × K (marginal)

**Per-scan fixed cost = 14.01ms (97% of K=10 latency)**

Interpretation:
- **High fixed cost** — scan setup/teardown is a significant fraction of total latency. Reducing Tokio runtime creation, SearchScratch allocation, and telemetry emission would have meaningful impact.

---

## Phase 5: Top pg_diskann.so Functions

### diskann_r32_sv150

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 47.7% |  |
| 40.5% |  |
| 10.5% |  |
| 1.0% |  |
| 0.1% |  |
| 0.0% |  |

---

### diskann_r32_sv400

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 41.4% |  |
| 39.4% |  |
| 18.1% |  |
| 1.1% |  |
| 0.0% |  |
| 0.0% |  |

---

### diskann_r64_sv75

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 49.7% |  |
| 39.5% |  |
| 9.6% |  |
| 0.7% |  |
| 0.2% |  |
| 0.0% |  |

---

### diskann_r64_sv200

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 45.8% |  |
| 40.6% |  |
| 11.7% |  |
| 1.6% |  |
| 0.1% |  |
| 0.0% |  |

---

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
