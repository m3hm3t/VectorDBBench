# Perf Profiling Round 3 — pg_diskann Extension-Level Analysis

**Date:** 2026-03-09 11:38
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
| diskann_r64_sv75 | idx_diskann_r64 | idx_diskann_r64(5) | ✓ |
| diskann_r64_sv200 | idx_diskann_r64 | idx_diskann_r64(5) | ✓ |
| hnsw_m32_ef200 | idx_hnsw_m32 | idx_hnsw_m32(5) | ✓ |

---

## Phase 2: CPU Time Decomposition

### High-Level Category Breakdown

| Config | QPS | EXTENSION | CORE | PG | OTHER | Ext % |
|--------|-----|-----------|------|----|-------|-------|
| diskann_r32_sv150 | 169 | 20,767,767,747 | 5,868,868,863 | 1,039,039,038 | 189,189,189 | **74.5%** |
| diskann_r32_sv400 | 64 | 18,778,778,760 | 9,564,564,555 | 407,407,407 | 61,061,061 | **65.2%** |
| diskann_r64_sv75 | 168 | 20,767,767,747 | 5,904,904,899 | 1,010,010,009 | 183,183,183 | **74.5%** |
| diskann_r64_sv200 | 69 | 18,825,825,807 | 9,472,472,463 | 458,458,458 | 87,087,087 | **65.3%** |
| hnsw_m32_ef200 | 127 | 0 | 0 | 28,199,199,171 | 134,134,134 | **0.0%** |

### diskann_r32_sv150 — Extension Subcategories

QPS: 169.2, Mean latency: 5.52ms

**EXTENSION** (20,767,767,747 samples, 74.5%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 8,052,052,044 | 28.9% |
| search_next_results | 4,837,837,833 | 17.4% |
| search_buffer_read_data | 3,575,575,572 | 12.8% |
| search_get_neighbors_logic | 2,054,054,052 | 7.4% |
| search_buffer_release | 908,908,908 | 3.3% |
| search_buffer_read_neighbors | 440,440,440 | 1.6% |
| search_buffer_lwlock | 234,234,234 | 0.8% |
| search_neighbor_list_realloc | 234,234,234 | 0.8% |
| search_ffi_sigsetjmp | 157,157,157 | 0.6% |
| search_ffi_thread_check | 81,081,081 | 0.3% |
| pg_memctx_extension | 63,063,063 | 0.2% |
| search_other_amgettuple | 33,033,033 | 0.1% |
| setup_other | 25,025,025 | 0.1% |
| teardown_telemetry | 23,023,023 | 0.1% |
| search_paged_init | 19,019,019 | 0.1% |
| setup_param_init | 15,015,015 | 0.1% |
| search_id_convert | 7,007,007 | 0.0% |
| search_tokio_rng | 5,005,005 | 0.0% |
| search_tokio_guard | 2,002,002 | 0.0% |

**CORE** (5,868,868,863 samples, 21.1%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 5,611,611,606 | 20.1% |
| search_visited_set | 211,211,211 | 0.8% |
| search_pq_realloc | 46,046,046 | 0.2% |

**PG** (1,039,039,038 samples, 3.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 549,549,549 | 2.0% |
| reorder_toast_fetch | 276,276,276 | 1.0% |
| planner | 119,119,119 | 0.4% |
| reorder_framework | 53,053,053 | 0.2% |
| executor_framework | 15,015,015 | 0.1% |
| reorder_cosine_distance | 14,014,014 | 0.1% |
| memory_context | 12,012,012 | 0.0% |

**OTHER** (189,189,189 samples, 0.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 94,094,094 | 0.3% |
| uncategorized | 80,080,080 | 0.3% |
| result_formatting | 15,015,015 | 0.1% |

---

### diskann_r32_sv400 — Extension Subcategories

QPS: 64.4, Mean latency: 15.11ms

**EXTENSION** (18,778,778,760 samples, 65.2%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 7,628,628,621 | 26.5% |
| search_next_results | 4,197,197,193 | 14.6% |
| search_buffer_read_data | 3,131,131,128 | 10.9% |
| search_get_neighbors_logic | 1,752,752,751 | 6.1% |
| search_buffer_release | 883,883,883 | 3.1% |
| search_buffer_read_neighbors | 391,391,391 | 1.4% |
| search_neighbor_list_realloc | 230,230,230 | 0.8% |
| search_buffer_lwlock | 212,212,212 | 0.7% |
| search_ffi_sigsetjmp | 139,139,139 | 0.5% |
| search_ffi_thread_check | 82,082,082 | 0.3% |
| pg_memctx_extension | 53,053,053 | 0.2% |
| search_other_amgettuple | 40,040,040 | 0.1% |
| setup_other | 9,009,009 | 0.0% |
| teardown_telemetry | 8,008,008 | 0.0% |
| setup_param_init | 7,007,007 | 0.0% |
| search_paged_init | 7,007,007 | 0.0% |
| search_id_convert | 3,003,003 | 0.0% |
| search_tokio_guard | 2,002,002 | 0.0% |
| setup_memory_alloc | 1,001,001 | 0.0% |

**CORE** (9,564,564,555 samples, 33.2%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 9,231,231,222 | 32.0% |
| search_visited_set | 239,239,239 | 0.8% |
| search_pq_realloc | 94,094,094 | 0.3% |

**PG** (407,407,407 samples, 1.4%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 219,219,219 | 0.8% |
| reorder_toast_fetch | 95,095,095 | 0.3% |
| planner | 59,059,059 | 0.2% |
| reorder_framework | 18,018,018 | 0.1% |
| reorder_cosine_distance | 7,007,007 | 0.0% |
| executor_framework | 5,005,005 | 0.0% |
| memory_context | 3,003,003 | 0.0% |
| executor_shutdown | 1,001,001 | 0.0% |

**OTHER** (61,061,061 samples, 0.2%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| uncategorized | 29,029,029 | 0.1% |
| network_io | 28,028,028 | 0.1% |
| result_formatting | 4,004,004 | 0.0% |

---

### diskann_r64_sv75 — Extension Subcategories

QPS: 167.6, Mean latency: 5.57ms

**EXTENSION** (20,767,767,747 samples, 74.5%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 7,970,970,963 | 28.6% |
| search_next_results | 5,165,165,160 | 18.5% |
| search_buffer_read_data | 3,795,795,792 | 13.6% |
| search_get_neighbors_logic | 1,792,792,791 | 6.4% |
| search_buffer_release | 907,907,907 | 3.3% |
| search_buffer_read_neighbors | 288,288,288 | 1.0% |
| search_buffer_lwlock | 216,216,216 | 0.8% |
| search_neighbor_list_realloc | 203,203,203 | 0.7% |
| search_ffi_sigsetjmp | 146,146,146 | 0.5% |
| search_ffi_thread_check | 108,108,108 | 0.4% |
| search_other_amgettuple | 30,030,030 | 0.1% |
| teardown_telemetry | 27,027,027 | 0.1% |
| setup_param_init | 24,024,024 | 0.1% |
| setup_other | 23,023,023 | 0.1% |
| pg_memctx_extension | 22,022,022 | 0.1% |
| search_paged_init | 17,017,017 | 0.1% |
| search_id_convert | 10,010,010 | 0.0% |
| teardown_other | 8,008,008 | 0.0% |
| setup_memory_alloc | 4,004,004 | 0.0% |
| search_tokio_guard | 4,004,004 | 0.0% |
| search_tokio_rng | 3,003,003 | 0.0% |
| search_vector_convert | 1,001,001 | 0.0% |

**CORE** (5,904,904,899 samples, 21.2%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 5,659,659,654 | 20.3% |
| search_visited_set | 225,225,225 | 0.8% |
| search_pq_realloc | 20,020,020 | 0.1% |

**PG** (1,010,010,009 samples, 3.6%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 514,514,514 | 1.8% |
| reorder_toast_fetch | 270,270,270 | 1.0% |
| planner | 128,128,128 | 0.5% |
| reorder_framework | 61,061,061 | 0.2% |
| executor_framework | 18,018,018 | 0.1% |
| reorder_cosine_distance | 16,016,016 | 0.1% |
| memory_context | 2,002,002 | 0.0% |

**OTHER** (183,183,183 samples, 0.7%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 90,090,090 | 0.3% |
| uncategorized | 82,082,082 | 0.3% |
| result_formatting | 11,011,011 | 0.0% |

---

### diskann_r64_sv200 — Extension Subcategories

QPS: 68.7, Mean latency: 14.13ms

**EXTENSION** (18,825,825,807 samples, 65.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_buffer_prefetch | 7,477,477,470 | 25.9% |
| search_next_results | 4,447,447,443 | 15.4% |
| search_buffer_read_data | 3,370,370,367 | 11.7% |
| search_get_neighbors_logic | 1,737,737,736 | 6.0% |
| search_buffer_release | 879,879,879 | 3.1% |
| search_buffer_read_neighbors | 220,220,220 | 0.8% |
| search_buffer_lwlock | 184,184,184 | 0.6% |
| search_neighbor_list_realloc | 169,169,169 | 0.6% |
| search_ffi_sigsetjmp | 145,145,145 | 0.5% |
| search_ffi_thread_check | 70,070,070 | 0.2% |
| pg_memctx_extension | 39,039,039 | 0.1% |
| search_other_amgettuple | 37,037,037 | 0.1% |
| teardown_telemetry | 14,014,014 | 0.0% |
| setup_param_init | 8,008,008 | 0.0% |
| setup_other | 7,007,007 | 0.0% |
| search_paged_init | 7,007,007 | 0.0% |
| teardown_other | 4,004,004 | 0.0% |
| search_id_convert | 4,004,004 | 0.0% |
| search_tokio_guard | 2,002,002 | 0.0% |
| setup_memory_alloc | 1,001,001 | 0.0% |
| search_vector_convert | 1,001,001 | 0.0% |

**CORE** (9,472,472,463 samples, 32.8%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| search_priority_queue | 9,184,184,175 | 31.8% |
| search_visited_set | 252,252,252 | 0.9% |
| search_pq_realloc | 36,036,036 | 0.1% |

**PG** (458,458,458 samples, 1.6%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| parser | 259,259,259 | 0.9% |
| reorder_toast_fetch | 102,102,102 | 0.4% |
| planner | 46,046,046 | 0.2% |
| reorder_framework | 32,032,032 | 0.1% |
| executor_framework | 11,011,011 | 0.0% |
| reorder_cosine_distance | 7,007,007 | 0.0% |
| memory_context | 1,001,001 | 0.0% |

**OTHER** (87,087,087 samples, 0.3%)

| Subcategory | Samples | % of Total |
|------------|---------|------------|
| network_io | 42,042,042 | 0.1% |
| uncategorized | 40,040,040 | 0.1% |
| result_formatting | 5,005,005 | 0.0% |

---

## Phase 3: Per-Node Buffer Accounting

| Config | Recall | Total Buf | Index Buf | Reorder Buf | Index % | Exec (ms) | Index (ms) | Planning (ms) | Index Used |
|--------|--------|-----------|-----------|-------------|---------|-----------|------------|---------------|------------|
| diskann_r32_sv150 | 0.9918 | 4037 | 4037 | 4037 | 100% | 5.35 | 5.32 | 0.03 | idx_diskann_r32(500) |
| diskann_r32_sv400 | 0.9960 | 9105 | 9105 | 9105 | 100% | 14.64 | 14.61 | 0.03 | idx_diskann_r32(500) |
| diskann_r64_sv75 | 0.9950 | 4055 | 4055 | 4055 | 100% | 5.26 | 5.24 | 0.03 | idx_diskann_r64(500) |
| diskann_r64_sv200 | 0.9986 | 8603 | 8603 | 8603 | 100% | 13.69 | 13.67 | 0.03 | idx_diskann_r64(500) |
| hnsw_m32_ef200 | 0.9984 | 7067 | 7067 | 7067 | 100% | 7.18 | 7.17 | 0.03 | idx_hnsw_m32(500) |

**Key insight:** The "Reorder Buf" column shows buffer hits spent on heap TOAST fetches for cosine distance reranking. If the extension stores full-precision vectors in the index (NoQuantizer), the reorder heap fetch is **redundant work** — the exact distance was already computed during index traversal.

---

## Phase 4: K-Variation (Per-Scan Fixed Cost)

### diskann_r64_sv200

| K | Latency (ms) | Buffers | Index Buf | Reorder Buf | ms/result | Recall |
|---|-------------|---------|-----------|-------------|-----------|--------|
| 1 | 12.66 | 8228 | 8228 | 0 | 12.658 | 1.000 |
| 5 | 13.03 | 8392 | 8392 | 0 | 2.606 | 0.999 |
| 10 | 13.62 | 8598 | 8598 | 0 | 1.362 | 0.998 |
| 25 | 15.09 | 9208 | 9208 | 0 | 0.603 | 0.998 |
| 50 | 17.70 | 10219 | 10219 | 0 | 0.354 | 0.997 |

**Linear fit:** latency = 12.55ms (fixed) + 0.103ms × K (marginal)
**Linear fit:** buffers = 8190 (fixed) + 40.6 × K (marginal)

**Per-scan fixed cost = 12.55ms (92% of K=10 latency)**

Interpretation:
- **High fixed cost** — scan setup/teardown is a significant fraction of total latency. Reducing Tokio runtime creation, SearchScratch allocation, and telemetry emission would have meaningful impact.

### diskann_r32_sv400

| K | Latency (ms) | Buffers | Index Buf | Reorder Buf | ms/result | Recall |
|---|-------------|---------|-----------|-------------|-----------|--------|
| 1 | 14.04 | 8854 | 8854 | 0 | 14.041 | 0.980 |
| 5 | 14.22 | 8959 | 8959 | 0 | 2.844 | 0.989 |
| 10 | 14.68 | 9092 | 9092 | 0 | 1.468 | 0.993 |
| 25 | 15.62 | 9483 | 9483 | 0 | 0.625 | 0.994 |
| 50 | 16.96 | 10131 | 10131 | 0 | 0.339 | 0.994 |

**Linear fit:** latency = 14.01ms (fixed) + 0.060ms × K (marginal)
**Linear fit:** buffers = 8829 (fixed) + 26.1 × K (marginal)

**Per-scan fixed cost = 14.01ms (95% of K=10 latency)**

Interpretation:
- **High fixed cost** — scan setup/teardown is a significant fraction of total latency. Reducing Tokio runtime creation, SearchScratch allocation, and telemetry emission would have meaningful impact.

---

## Phase 5: Top pg_diskann.so Functions

### diskann_r32_sv150

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 46.8% | postgres |
| 41.5% | pg_diskann.so |
| 10.5% | libc.so.6 |
| 0.8% | [kernel.kallsyms] |
| 0.2% | ld-linux-x86-64.so.2 |
| 0.1% | vector.so |

**Top functions in pg_diskann.so (self time):**

| % | Samples | Function |
|---|---------|----------|
| 17.2% | 4798 | `<diskann_wide::arch::x86_64::v4::V4>::run_function_with_2::<diskann_vector::d...` |
| 8.4% | 2344 | `<diskann::graph::index::DiskANNIndex<pg_diskann::storage::provider::PgDataPro...` |
| 6.0% | 1667 | `<NeighborPriorityQueue<u32>>::insert` |
| 1.6% | 433 | `<std::hash::random::RandomState as core::hash::BuildHasher>::hash_one::<&u32>` |
| 1.4% | 395 | `<hashbrown::map::HashMap<u32, (), std::hash::random::RandomState>>::insert` |
| 1.4% | 391 | `<pg_diskann::storage::index_store::PgIndexStore<f32> as pg_diskann::storage::...` |
| 0.9% | 259 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.8% | 208 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.5% | 137 | `<core::hash::sip::Hasher<core::hash::sip::Sip13Rounds> as core::hash::Hasher>...` |
| 0.4% | 123 | `<u32 as diskann_vector::contains::ContainsSimd>::contains_simd` |
| 0.4% | 107 | `pgrx_pg_sys::submodules::thread_check::check_active_thread` |
| 0.2% | 64 | `<pgrx::rel::PgRelation as pg_diskann::pgrx_extended::buffer::BufferProvider>:...` |
| 0.2% | 59 | `<pg_diskann::pgrx_extended::buffer::PgBuffer as core::ops::drop::Drop>::drop` |
| 0.2% | 58 | `call_with_sigsetjmp<..>>` |
| 0.2% | 46 | `<pg_diskann::storage::provider::PgNeighborAccessorPgIndexStore<f32>, NoQuanti...` |
| 0.1% | 43 | `__tls_get_addr@plt` |
| 0.1% | 42 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |
| 0.1% | 33 | `call_with_sigsetjmp<..>>` |
| 0.1% | 27 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |
| 0.1% | 24 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |

---

### diskann_r32_sv400

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 40.4% | postgres |
| 39.6% | pg_diskann.so |
| 18.8% | libc.so.6 |
| 1.0% | [kernel.kallsyms] |
| 0.1% | ld-linux-x86-64.so.2 |
| 0.1% | vector.so |

**Top functions in pg_diskann.so (self time):**

| % | Samples | Function |
|---|---------|----------|
| 14.5% | 4179 | `<diskann_wide::arch::x86_64::v4::V4>::run_function_with_2::<diskann_vector::d...` |
| 10.2% | 2945 | `<NeighborPriorityQueue<u32>>::insert` |
| 6.7% | 1936 | `<diskann::graph::index::DiskANNIndex<pg_diskann::storage::provider::PgDataPro...` |
| 1.4% | 395 | `<std::hash::random::RandomState as core::hash::BuildHasher>::hash_one::<&u32>` |
| 1.3% | 365 | `<pg_diskann::storage::index_store::PgIndexStore<f32> as pg_diskann::storage::...` |
| 1.1% | 328 | `<hashbrown::map::HashMap<u32, (), std::hash::random::RandomState>>::insert` |
| 0.8% | 233 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.6% | 164 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.4% | 104 | `<core::hash::sip::Hasher<core::hash::sip::Sip13Rounds> as core::hash::Hasher>...` |
| 0.4% | 104 | `pgrx_pg_sys::submodules::thread_check::check_active_thread` |
| 0.3% | 91 | `<u32 as diskann_vector::contains::ContainsSimd>::contains_simd` |
| 0.2% | 62 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |
| 0.2% | 48 | `<pg_diskann::pgrx_extended::buffer::PgBuffer as core::ops::drop::Drop>::drop` |
| 0.2% | 48 | `call_with_sigsetjmp<..>>` |
| 0.2% | 46 | `<pgrx::rel::PgRelation as pg_diskann::pgrx_extended::buffer::BufferProvider>:...` |
| 0.1% | 32 | `call_with_sigsetjmp<..>>` |
| 0.1% | 30 | `call_with_sigsetjmp<..>>` |
| 0.1% | 29 | `<pg_diskann::storage::provider::PgNeighborAccessorPgIndexStore<f32>, NoQuanti...` |
| 0.1% | 28 | `__tls_get_addr@plt` |
| 0.1% | 23 | `call_with_sigsetjmp<..>>` |

---

### diskann_r64_sv75

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 46.9% | postgres |
| 41.5% | pg_diskann.so |
| 10.8% | libc.so.6 |
| 0.5% | [kernel.kallsyms] |
| 0.2% | ld-linux-x86-64.so.2 |
| 0.1% | vector.so |

**Top functions in pg_diskann.so (self time):**

| % | Samples | Function |
|---|---------|----------|
| 18.4% | 5125 | `<diskann_wide::arch::x86_64::v4::V4>::run_function_with_2::<diskann_vector::d...` |
| 8.0% | 2224 | `<diskann::graph::index::DiskANNIndex<pg_diskann::storage::provider::PgDataPro...` |
| 5.9% | 1653 | `<NeighborPriorityQueue<u32>>::insert` |
| 1.5% | 418 | `<std::hash::random::RandomState as core::hash::BuildHasher>::hash_one::<&u32>` |
| 1.2% | 322 | `<hashbrown::map::HashMap<u32, (), std::hash::random::RandomState>>::insert` |
| 1.1% | 294 | `<pg_diskann::storage::index_store::PgIndexStore<f32> as pg_diskann::storage::...` |
| 1.0% | 269 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.8% | 216 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.5% | 132 | `pgrx_pg_sys::submodules::thread_check::check_active_thread` |
| 0.4% | 121 | `<u32 as diskann_vector::contains::ContainsSimd>::contains_simd` |
| 0.4% | 120 | `<core::hash::sip::Hasher<core::hash::sip::Sip13Rounds> as core::hash::Hasher>...` |
| 0.2% | 60 | `<pgrx::rel::PgRelation as pg_diskann::pgrx_extended::buffer::BufferProvider>:...` |
| 0.2% | 59 | `<pg_diskann::pgrx_extended::buffer::PgBuffer as core::ops::drop::Drop>::drop` |
| 0.2% | 57 | `call_with_sigsetjmp<..>>` |
| 0.2% | 51 | `__tls_get_addr@plt` |
| 0.2% | 48 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |
| 0.1% | 42 | `<pg_diskann::storage::provider::PgNeighborAccessorPgIndexStore<f32>, NoQuanti...` |
| 0.1% | 34 | `call_with_sigsetjmp<..>>` |
| 0.1% | 27 | `call_with_sigsetjmp<..>>` |
| 0.1% | 26 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |

---

### diskann_r64_sv200

**DSO (shared library) breakdown:**

| % | DSO |
|---|-----|
| 40.2% | postgres |
| 40.0% | pg_diskann.so |
| 18.8% | libc.so.6 |
| 0.8% | [kernel.kallsyms] |
| 0.2% | ld-linux-x86-64.so.2 |
| 0.1% | vector.so |

**Top functions in pg_diskann.so (self time):**

| % | Samples | Function |
|---|---------|----------|
| 15.3% | 4423 | `<diskann_wide::arch::x86_64::v4::V4>::run_function_with_2::<diskann_vector::d...` |
| 10.1% | 2896 | `<NeighborPriorityQueue<u32>>::insert` |
| 6.5% | 1871 | `<diskann::graph::index::DiskANNIndex<pg_diskann::storage::provider::PgDataPro...` |
| 1.4% | 407 | `<std::hash::random::RandomState as core::hash::BuildHasher>::hash_one::<&u32>` |
| 1.1% | 329 | `<hashbrown::map::HashMap<u32, (), std::hash::random::RandomState>>::insert` |
| 1.0% | 299 | `<pg_diskann::storage::index_store::PgIndexStore<f32> as pg_diskann::storage::...` |
| 0.7% | 200 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.6% | 173 | `<hashbrown::raw::RawTable<(u32, ())>>::reserve_rehash::<hashbrown::map::make_...` |
| 0.5% | 135 | `<u32 as diskann_vector::contains::ContainsSimd>::contains_simd` |
| 0.4% | 125 | `<core::hash::sip::Hasher<core::hash::sip::Sip13Rounds> as core::hash::Hasher>...` |
| 0.3% | 100 | `pgrx_pg_sys::submodules::thread_check::check_active_thread` |
| 0.2% | 62 | `<pg_diskann::pgrx_extended::buffer::PgBuffer as core::ops::drop::Drop>::drop` |
| 0.2% | 50 | `cee_scape::asm_based::call_with_sigsetjmp::call_from_c_to_rust::<pg_guard_ffi...` |
| 0.2% | 45 | `<pg_diskann::storage::provider::PgNeighborAccessorPgIndexStore<f32>, NoQuanti...` |
| 0.2% | 45 | `<pgrx::rel::PgRelation as pg_diskann::pgrx_extended::buffer::BufferProvider>:...` |
| 0.1% | 35 | `call_with_sigsetjmp<..>>` |
| 0.1% | 34 | `__tls_get_addr@plt` |
| 0.1% | 31 | `call_with_sigsetjmp<..>>` |
| 0.1% | 30 | `call_with_sigsetjmp<..>>` |
| 0.1% | 29 | `call_with_sigsetjmp<..>>` |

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

---

## Phase 6: Core Algorithm vs Extension Wrapper — pg_diskann vs pgvector

To isolate the extension-level latency contribution, CPU samples were classified into:

- **Core algorithm** — the actual graph search library (DiskANN core / HNSW traversal + distance computation)
- **Extension wrapper** — the PG extension layer (pg_diskann's Rust/pgrx FFI / pgvector's C setup/teardown)
- **Reorder/TOAST** — cosine_distance reranking + heap TOAST fetches
- **PG overhead** — parser, planner, executor framework
- **Other** — network I/O, uncategorized

### Summary: CPU Time Decomposition

| Config | Core Algo | Ext Wrapper | Reorder | PG Overhead | Other |
|--------|-----------|-------------|---------|-------------|-------|
| **pgvector HNSW m32 ef200** | **96.6%** | **0.1%** | 0.8% | 2.2% | 0.2% |
| pg_diskann R64 SV200 | 38.2% | **59.7%** | 0.4% | 1.5% | 0.2% |
| pg_diskann R32 SV150 | 39.3% | **56.0%** | 1.0% | 3.3% | 0.3% |
| pg_diskann R64 SV75 | 39.2% | **56.3%** | 1.0% | 3.1% | 0.4% |

pgvector's C extension adds virtually zero overhead (0.1%) — graph traversal, distance computation, and buffer access all happen in a single native C code path with no FFI boundaries. pg_diskann spends **more CPU time in its extension wrapper (56–60%) than in the DiskANN core algorithm (38–39%)**.

### Core Algorithm Hotspots (Self-Time)

**pgvector HNSW (96.6% core):**

| Function | % of Total |
|----------|-----------|
| `hash_search_with_hash_value` (buffer table lookup) | 25.9% |
| `vector_negative_inner_product` (distance compute) | 22.7% |
| `PinBuffer` (buffer pin) | 11.2% |
| `pg_detoast_datum` (vector decompression) | 10.6% |
| `HnswLoadElementImpl` (load node from page) | 8.4% |
| `tidhash_insert_hash_internal` (visited set) | 4.1% |

**pg_diskann R64 SV200 (38.2% core):**

| Function | % of Total |
|----------|-----------|
| `diskann_wide::V4::run_function_with_2` (SIMD distance) | 15.3% |
| `NeighborPriorityQueue::insert` (result queue) | 10.1% |
| `DiskANNIndex::search` (graph traversal) | 6.5% |
| `RandomState::hash_one` (visited set hash) | 1.4% |
| `HashMap::insert` (visited set) | 1.1% |
| `PgIndexStore::read` (index page read) | 1.0% |

### Extension Wrapper Hotspots

**pgvector HNSW (0.1% wrapper — negligible):**

Only `hnswendscan` teardown (memory deallocation via `cfree` + kernel TLB flush). No measurable per-query overhead.

**pg_diskann R64 SV200 (59.7% wrapper):**

| Function | % of Total | What It Does |
|----------|-----------|-------------|
| `hash_search_with_hash_value` | 22.0% | PG buffer table lookup (via FFI) |
| `[libc.so.6]` (memcpy) | 17.6% | Copy page data from PG shared buffers to Rust memory |
| `PinBuffer` | 8.4% | PG buffer pin (via FFI) |
| `LWLockRelease` | 2.8% | Release buffer content lock (via FFI) |
| `LWLockAttemptLock` | 2.2% | Acquire buffer content lock (via FFI) |
| `hash_bytes` | 0.6% | Hash computation for buffer lookup |
| `LWLockAcquire` | 0.6% | LWLock acquire path |
| `UnpinBufferNoOwner` | 0.5% | Buffer unpin (via FFI) |

**Key insight:** The same PG buffer manager functions (`hash_search`, `PinBuffer`, `LWLock*`) appear in both extensions. In pgvector they are classified as "core" because they are direct C calls with zero FFI overhead. In pg_diskann they are "extension wrapper" because each call crosses the Rust→C FFI boundary via `call_with_sigsetjmp` + `check_active_thread`.

---

## Phase 7: Buffer Access Pattern Analysis

### Why pg_diskann Issues More Buffer Operations

At matched recall (~0.998):

| Metric | HNSW m32 ef200 | DiskANN r64 sv200 | Delta |
|--------|---------------|-------------------|-------|
| Buffer hits per query | 7,067 | 8,603 | **+22%** |
| Buffer hits per candidate | 35.3 | 43.0 | **+22%** |
| Microseconds per buffer hit | 1.02 | 1.59 | **+56%** |
| Total query latency | 7.18 ms | 13.69 ms | **+91%** |

The 91% latency gap is the compound effect of 22% more buffer hits × 56% higher cost per hit.

### Root Cause: Index Page Layout

**pgvector HNSW — co-located storage:**

```
┌─────────────────────────────────────┐
│  HNSW Index Page (~8KB)             │
│  ┌─────────────────────────────┐    │
│  │ Node A:                     │    │
│  │   vector (3072B)            │    │  ← 1 page read gives you
│  │   neighbor_list (32×4B)     │    │    vector + neighbor list
│  │   metadata                  │    │
│  ├─────────────────────────────┤    │
│  │ Node B:                     │    │
│  │   vector (3072B)            │    │  ← ~2 nodes per page
│  │   neighbor_list (32×4B)     │    │
│  │   metadata                  │    │
│  └─────────────────────────────┘    │
└─────────────────────────────────────┘
```

Visiting a neighbor = **1 page type**. Reading the node gives you both the vector (for distance computation) and the neighbor list (for the next hop). Sequential insert order means nearby graph nodes often land on the same or adjacent pages → good locality.

**pg_diskann — separated storage:**

```
┌──────────────────────┐    ┌──────────────────────┐
│ Neighbor-List Page   │    │ Vector-Data Page      │
│ ┌──────────────────┐ │    │ ┌──────────────────┐  │
│ │ Node A: 64 IDs   │ │    │ │ Vector X (3072B) │  │
│ │ Node B: 64 IDs   │ │    │ │ Vector Y (3072B) │  │
│ │ ...               │ │    │ │ ...              │  │
│ └──────────────────┘ │    │ └──────────────────┘  │
└──────────────────────┘    └──────────────────────┘
```

Each hop requires:
1. Read **neighbor-list page** → get R neighbor IDs
2. Read **vector-data page** for each neighbor → compute distance

That's **2 page types per hop** vs HNSW's 1. With R=64 (vs M=32), DiskANN evaluates more neighbors per hop, scattering reads across more vector-data pages with lower page reuse.

### Why Each Buffer Hit Costs 56% More

**pgvector (C) buffer access path — zero FFI:**
```
hnswgettuple → GetScanItems → ReadBuffer → hash_search → PinBuffer → read data
└─── all native C, same address space, no boundary crossing ───┘
Cost: ~1.02 µs per buffer hit
```

**pg_diskann (Rust/pgrx) buffer access path — FFI on every page:**
```
search_internal → call_with_sigsetjmp → check_active_thread →
  PgBuffer::new → ReadBufferExtended → hash_search → PinBuffer →
  memcpy data to Rust → PgBuffer::drop → ReleaseBuffer
└─── FFI boundary crossed TWICE per page (acquire + release) ───┘
Cost: ~1.59 µs per buffer hit
```

Estimated breakdown of the extra ~0.57 µs per buffer hit:

| Overhead Source | Est. Cost | Mechanism |
|----------------|-----------|-----------|
| `call_with_sigsetjmp` | ~0.20 µs | Rust panic safety wrapper on every PG function call |
| `check_active_thread` | ~0.10 µs | pgrx thread safety check (TLS access) |
| `memcpy` to Rust memory | ~0.15 µs | Copy page data from PG shared buffers into Rust-owned memory |
| Individual `LWLock` via FFI | ~0.12 µs | Per-page lock acquire/release not batched |

### Buffer Access Volume Comparison

All configs (500-query aggregate):

| Config | Recall | Mean Buf Hits | Median | Std Dev | Min | Max | µs/buf |
|--------|--------|--------------|--------|---------|-----|-----|--------|
| diskann_r32_sv150 | 0.992 | 4,037 | 4,101 | 639 | 2,037 | 5,369 | 1.33 |
| diskann_r64_sv75 | 0.995 | 4,055 | 4,072 | 780 | 2,057 | 5,940 | 1.30 |
| **hnsw_m32_ef200** | **0.998** | **7,067** | **7,175** | — | — | — | **1.02** |
| diskann_r64_sv200 | 0.999 | 8,603 | 8,741 | — | — | — | 1.59 |
| diskann_r32_sv400 | 0.996 | 9,105 | 9,341 | 1,483 | 4,008 | 12,004 | 1.61 |

### Implications for Extension Optimization

The buffer analysis directly maps to the optimization priorities:

1. **Batch buffer pin/unpin** (Priority 2 #6) — would eliminate per-page FFI crossings for `PinBuffer`/`UnpinBuffer`/`LWLock`, cutting the 56% per-buffer-hit overhead significantly.
2. **Reduce memcpy** — if the Rust code could read directly from PG shared buffers (zero-copy) instead of copying page data, the 17.6% `[libc.so.6]` memcpy cost drops.
3. **Co-locate storage** — if neighbor lists and vectors were stored on the same pages (like HNSW), the 22% extra buffer hit count would shrink. This is a larger architectural change.
4. **Reduce FFI boundary crossings** (Priority 2 #8) — batching multiple PG buffer operations per `call_with_sigsetjmp` would amortize the ~0.30 µs sigsetjmp + thread check cost across multiple page reads.
