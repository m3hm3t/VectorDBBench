# Perf Profiling Round 1 — HNSW vs DiskANN on PostgreSQL 17.7

**Date:** 2025-07-18
**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB RAM)
**PostgreSQL 17.7** — pgvector 0.8.1 (HNSW), pg_diskann 0.6.3 (DiskANN)
**Dataset:** Cohere-Medium-1M (768-dim, cosine distance, 1M vectors, 1000 queries, K=10)
**Profiler:** Linux perf 6.17.9 — software events only (Azure Hyper-V, no hardware PMU)

---

## Executive Summary

**DiskANN's primary bottleneck is PostgreSQL buffer manager overhead, not distance computation.**

At matched recall (~0.992), HNSW delivers **252 QPS** vs DiskANN-r32's **193 QPS** (1.31×) and DiskANN-r64's **198 QPS** (1.27×). The gap widens dramatically at ~0.997 recall: HNSW **139 QPS** vs DiskANN-r32 **72 QPS** (1.94×).

Flamegraph profiling reveals ~35% of CPU time for both indexes goes to PG buffer manager (`hash_search_with_hash_value` + `PinBuffer` + `LWLock*`). Since DiskANN does more total work per query at matched recall, it pays this tax more frequently.

**Critical overlooked signal:** Page faults show a 10,000× difference at high recall — DiskANN-r64 at L=200 triggers **88,809 page faults** vs HNSW at ef=200's **9 page faults**. This suggests DiskANN's access pattern causes significant memory-mapping pressure beyond the shared buffer pool.

---

## 1. Phase 1: Performance at Three Recall Bands

### QPS / Recall / Latency

| Recall Band | Index | Search Param | QPS | Recall | P50 (ms) | P99 (ms) | vs HNSW |
|-------------|-------|-------------|-----|--------|----------|----------|---------|
| ~0.978 | HNSW m32 | ef=40 | **538** | 0.9766 | 1.86 | 2.87 | — |
| ~0.978 | DA-r32 | L=75 | 336 | 0.9767 | 3.00 | 3.85 | 1.60× slower |
| ~0.978 | DA-r64 | L=30 | 373 | 0.9798 | 2.68 | 3.68 | 1.44× slower |
| ~0.992 | HNSW m32 | ef=100 | **252** | 0.9920 | 4.01 | 5.55 | — |
| ~0.992 | DA-r32 | L=150 | 193 | 0.9885 | 5.27 | 6.53 | 1.31× slower |
| ~0.992 | DA-r64 | L=75 | 198 | 0.9918 | 5.08 | 6.69 | 1.27× slower |
| ~0.997 | HNSW m32 | ef=200 | **139** | 0.9972 | 7.26 | 10.25 | — |
| ~0.997 | DA-r32 | L=400 | 72 | 0.9950 | 14.09 | 19.03 | 1.94× slower |
| ~0.997 | DA-r64 | L=200 | 74 | 0.9973 | 13.51 | 19.75 | 1.88× slower |

**Key takeaway:** HNSW advantage grows at higher recall: 1.3-1.6× at ~0.978, up to **1.9×** at ~0.997. DiskANN latency growth is super-linear as recall increases.

### EXPLAIN BUFFERS — Shared Buffer Hits (single representative query)

| Recall Band | HNSW m32 | DiskANN r32 | DiskANN r64 |
|-------------|----------|-------------|-------------|
| ~0.978 | 1,686 | 2,314 | 2,334 |
| ~0.992 | 3,909 | 3,996 | 4,064 |
| ~0.997 | 7,193 | 9,076 | 8,575 |

At ~0.992, buffer hit counts are within 4%. At ~0.997, DiskANN-r32 uses **26% more** buffer hits than HNSW (9,076 vs 7,193). Buffer hits scale linearly with search list size — the cost is **per-buffer CPU overhead**, not I/O.

### Page Faults — The Smoking Gun

| Index | Search Param | Page Faults | Recall |
|-------|-------------|------------|--------|
| HNSW m32 | ef=40 | **3** | 0.977 |
| HNSW m32 | ef=100 | **11** | 0.992 |
| HNSW m32 | ef=200 | **9** | 0.997 |
| DA-r32 | L=75 | **0** | 0.977 |
| DA-r32 | L=150 | **1,398** | 0.989 |
| DA-r32 | L=400 | **10,185** | 0.995 |
| DA-r64 | L=30 | **0** | 0.980 |
| DA-r64 | L=75 | **0** | 0.992 |
| DA-r64 | L=200 | **88,809** | 0.997 |

HNSW page faults stay in single digits regardless of recall. DiskANN page faults explode at high search list values:
- DA-r32 L=400: **10,185** page faults (1,132× more than HNSW ef=200)
- DA-r64 L=200: **88,809** page faults (9,868× more than HNSW ef=200)

This is a critical finding. Page faults imply DiskANN's access pattern at high recall touches memory regions outside the working set — possibly OS page cache thrashing, mmap'd index pages, or Rust allocator behavior during beam search.

### Context Switches

| Index | Search Param | Context Switches |
|-------|-------------|-----------------|
| HNSW m32 | ef=40 | 10 |
| HNSW m32 | ef=100 | 5 |
| HNSW m32 | ef=200 | 6 |
| DA-r32 | L=75 | 2 |
| DA-r32 | L=150 | 6 |
| DA-r32 | L=400 | 83 |
| DA-r64 | L=30 | 1 |
| DA-r64 | L=75 | 2 |
| DA-r64 | L=200 | 3 |

Context switches are low for all configs. DA-r32 L=400 shows slightly elevated context switches (83), possibly related to page fault handling.

---

## 2. Phase 2: Flamegraph Analysis — CPU Hotspot Comparison

**Profiling config:** `perf record -e cpu-clock -g -F 999` for 20 seconds at ~0.992 recall band.

### Top Functions

#### HNSW m32 (ef=100) — 252 QPS

| Rank | % CPU | Function | Category |
|------|-------|----------|----------|
| 1 | **24.0%** | `vector_negative_inner_product` | Distance computation |
| 2 | **23.1%** | `hash_search_with_hash_value` | PG buffer manager |
| 3 | **11.1%** | `pg_detoast_datum` | TOAST decompression |
| 4 | **9.9%** | `PinBuffer` | PG buffer manager |
| 5 | **9.2%** | `HnswLoadElementImpl` | HNSW graph traversal |
| 6 | 3.3% | `tidhash_insert_hash_internal` | HNSW visited set |
| 7 | 1.8% | `HnswLoadUnvisitedFromDisk` | HNSW graph traversal |
| 8 | 1.7% | `LWLockRelease` | PG locking |
| 9 | 1.7% | `LWLockAttemptLock` | PG locking |
| 10 | 1.3% | libc (memcpy) | Memory ops |

#### DiskANN r32 (L=150) — 193 QPS

| Rank | % CPU | Function | Category |
|------|-------|----------|----------|
| 1 | **22.0%** | `hash_search_with_hash_value` | PG buffer manager |
| 2 | **18.6%** | `V4::run_function_with_2` (AVX-512 cosine) | Distance computation |
| 3 | **9.3%** | `PinBuffer` | PG buffer manager |
| 4 | **9.0%** | `DiskANNIndex::search_internal` closure | Graph traversal |
| 5 | **6.3%** | `NeighborPriorityQueue::insert` | Priority queue |
| 6 | 3.0% | `LWLockRelease` | PG locking |
| 7 | 2.7% | `LWLockAttemptLock` | PG locking |
| 8 | 1.7% | `hash_one::<&u32>` | Visited set hashing |
| 9 | 1.5% | libc (memcpy) | Memory ops |
| 10 | 1.4% | `PgIndexStore::get_neighbors` | Neighbor list read |

#### DiskANN r64 (L=75) — 198 QPS

| Rank | % CPU | Function | Category |
|------|-------|----------|----------|
| 1 | **21.7%** | `hash_search_with_hash_value` | PG buffer manager |
| 2 | **18.7%** | `V4::run_function_with_2` (AVX-512 cosine) | Distance computation |
| 3 | **9.7%** | `DiskANNIndex::search_internal` closure | Graph traversal |
| 4 | **9.1%** | `PinBuffer` | PG buffer manager |
| 5 | **6.4%** | `NeighborPriorityQueue::insert` | Priority queue |
| 6 | 3.1% | `LWLockRelease` | PG locking |
| 7 | 2.6% | `LWLockAttemptLock` | PG locking |
| 8 | 1.7% | libc (memcpy) | Memory ops |
| 9 | 1.5% | `hash_one::<&u32>` | Visited set hashing |
| 10 | 1.3% | `HashMap::insert` | Visited set insert |

### Flamegraph SVGs

- [flamegraph_hnsw_m32_sv100.svg](flamegraph_hnsw_m32_sv100.svg) — HNSW at ef=100
- [flamegraph_diskann_r32_sv150.svg](flamegraph_diskann_r32_sv150.svg) — DiskANN r32 at L=150
- [flamegraph_diskann_r64_sv75.svg](flamegraph_diskann_r64_sv75.svg) — DiskANN r64 at L=75

---

## 3. Category-Level CPU Breakdown

| Category | HNSW m32 | DA-r32 | DA-r64 | Notes |
|----------|----------|--------|--------|-------|
| **Distance Computation** | 24.0% | 18.6% | 18.7% | HNSW scalar/SSE, DiskANN AVX-512 |
| **PG Buffer Manager** | **36.4%** | **35.1%** | **33.4%** | Dominant cost for all |
| &emsp;hash_search_with_hash_value | 23.1% | 22.0% | 21.7% | Buffer hash table lookup |
| &emsp;PinBuffer | 9.9% | 9.3% | 9.1% | Buffer pin/unpin |
| &emsp;LWLock* | 3.4% | 5.7% | 5.7% | DiskANN has higher lock contention |
| **TOAST/Decompression** | 11.1% | 0% | 0% | HNSW-only; DiskANN stores vectors inline |
| **Graph Traversal** | 11.0% | 9.0% | 9.7% | search_internal closure + load functions |
| **Visited Set / Hashing** | 3.3% | 4.5% | 4.7% | Rust HashMap vs pgvector tidhash |
| **Priority Queue** | — | **6.3%** | **6.4%** | DiskANN-only beam search overhead |
| **hashbrown rehash** | — | 1.6% | 1.0% | Rust HashMap resizing |
| **Memory Ops (libc)** | 1.3% | 4.4% | 4.3% | memcpy, memset |
| **Neighbor List Read** | — | 1.4% | 1.1% | DiskANN get_neighbors |
| **PGRX Safety** | — | 0.5% | 0.5% | Thread check overhead |

---

## 4. Root Cause Analysis

### The PG Buffer Manager Tax (~35%)

Both indexes pay approximately 35% of CPU time to the PostgreSQL shared buffer pool — dominated by `hash_search_with_hash_value` (the dynahash lookup for each buffer page access). Each buffer access requires:
1. Hash table lookup (23% alone)
2. PinBuffer (9%)
3. LWLock acquire/release (3-6%)

Since DiskANN needs more work per query at matched recall, it invokes this path more times, amplifying the tax.

### DiskANN's Savings vs HNSW

| Advantage | CPU Savings |
|-----------|------------|
| AVX-512 distance (vs scalar/SSE) | **-5.4%** |
| No TOAST decompression | **-11.1%** |
| **Total savings** | **-16.5%** |

### DiskANN's Additional Costs vs HNSW

| Cost | CPU Penalty |
|------|-----------|
| Priority queue (NeighborPriorityQueue) | **+6.3%** |
| Higher LWLock contention | **+2.3%** |
| Visited-set HashMap overhead | **+1.2%** |
| hashbrown rehash | **+1.6%** |
| Neighbor list read (get_neighbors) | **+1.4%** |
| Memory ops (higher libc%) | **+3.1%** |
| PGRX safety | **+0.5%** |
| **Total penalties** | **+16.4%** |

DiskANN's savings (~16.5%) roughly offset its penalties (~16.4%). The remaining performance gap comes from **doing more total work per query** — more buffer accesses, more distance computations, more hash lookups — even though each individual operation is similarly efficient.

### The Page Fault Problem

The most dramatic signal from Phase 1 is the page fault divergence:
- HNSW: 3-11 page faults regardless of search parameter
- DiskANN: 0 at low search params, then **exponential growth** — up to 88,809 at DA-r64 L=200

This suggests DiskANN's high-recall search pattern causes memory access beyond the hot working set, Potential causes:
1. **Rust allocator behavior:** Beam search at high L values allocates larger visited-set HashMaps that trigger mmap/munmap
2. **Index page access pattern:** Wider graph traversal touches cold index pages
3. **Neighbor list reads:** At high L, reading more neighbor lists from scattered index pages

**This is the top investigation target for round 2.**

---

## 5. Optimization Recommendations for pg_diskann

### High Impact (>5% potential CPU reduction)

1. **Reduce buffer manager interactions.** The #1 bottleneck (35% of CPU).
   - Process-local page cache for recently-visited neighbor lists
   - Batch buffer reads / prefetching
   - Custom buffer code path for hot index pages

2. **Optimize priority queue.** 6.3% of CPU.
   - Switch from sorted array to binary heap
   - Fixed-size beam search buffer

3. **Fix page fault explosion.** Unknown but potentially large impact at high recall.
   - Pre-allocate visited-set capacity to avoid rehashing/reallocation
   - Investigate Rust allocator mmap behavior at large L values

### Medium Impact (2-5%)

4. **Optimize visited-set data structure.** 4.5% combined.
   - Pre-allocate HashMap with expected capacity (eliminates rehash)
   - Consider bitset or bloom filter (node IDs are compact u32)

5. **Reduce LWLock contention.** 5.7% vs HNSW's 3.4%.
   - Investigate why DiskANN holds locks longer or acquires more frequently

### Low Impact (<2%)

6. **Remove PGRX thread check.** 0.5% savings.
7. **SIMD distance already well-optimized.** AVX-512 at 18.6% is near-optimal for 768-dim cosine.

---

## 6. Index Build Metrics

| Index | Build Time (s) | Index Size |
|-------|---------------|------------|
| HNSW m32 (m=32, ef_construction=256) | 240-252 | 3.8 GB |
| DiskANN r32 (R=32, l_value_ib=200) | 254-282 | 4.0 GB |
| DiskANN r64 (R=64, l_value_ib=200) | 404-445 | 4.2 GB |

---

## 7. Environment Details

- **Kernel settings:** perf_event_paranoid=-1, yama.ptrace_scope=0, kptr_restrict=0
- **PG tuning:** shared_buffers=32GB, effective_cache_size=96GB, huge_pages=on, wal_level=minimal, jit=off
- **Hardware PMU:** Not available on Azure Hyper-V — all hardware counters (cycles, instructions, cache-misses) reported `<not supported>`. Profiling used software events (cpu-clock, task-clock, page-faults, context-switches).
- **Table:** `bench_cohere_medium_1m` (8,283 MB heap)

---

## 8. Round 2 Investigation Plan

Based on the page fault signal and buffer manager dominance, round 2 will focus on:

1. **Per-query buffer distribution** — EXPLAIN BUFFERS for 1000 queries to see variance and outliers
2. **Page fault call stacks** — `perf record -e page-faults -g` to identify which code paths trigger faults
3. **Differential flamegraph** — HNSW vs DiskANN using FlameGraph's `difffolded.pl`
4. **PG wait event sampling** — poll `pg_stat_activity.wait_event` during query execution
5. **Focus on high-recall band** (~0.997) where the page fault delta is most extreme
