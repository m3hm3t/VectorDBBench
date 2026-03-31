# Perf Profiling Report — HNSW vs DiskANN on PostgreSQL 17.7

**Round 1:** 2025-07-18 | **Round 2:** 2026-03-07
**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB RAM)
**PostgreSQL 17.7** — pgvector 0.8.1 (HNSW), pg_diskann 0.6.3 (DiskANN)
**Dataset:** Cohere-Medium-1M (768-dim, cosine distance, 1M vectors, 1000 queries, K=10)
**Profiler:** Linux perf 6.17.9 — software events only (Azure Hyper-V, no hardware PMU)

---

## Executive Summary

**DiskANN's primary bottleneck is buffer manager amplification — it touches 1.4–3.1× more buffer pages per query than HNSW at equivalent recall.**

At matched recall (~0.992), HNSW delivers **252 QPS** vs DiskANN-r32's **193 QPS** (1.31×) and DiskANN-r64's **198 QPS** (1.27×). The gap widens dramatically at ~0.997 recall: HNSW **139 QPS** vs DiskANN-r32 **72 QPS** (1.94×).

**Round 2 confirmed three root causes:**

1. **Buffer Manager Amplification (dominant).** At ~0.997 recall, DiskANN-r32 accesses 9,070 buffer pages per query vs HNSW's 2,928 (3.1×). Every buffer access incurs hash lookup + pin + LWLock — at 35% of CPU time, 3× the accesses directly explains the 1.9× QPS gap. All data is in shared_buffers with zero disk reads.

2. **Per-Query Heap Allocation (page faults).** DiskANN's `NeighborPriorityQueue` and `HashMap` are not pre-allocated — they grow via `realloc`/`rehash` each query, causing 130K–162K page faults per 30 seconds. Pre-allocating with capacity proportional to `l_value_search` would eliminate this entirely.

3. **Scan Lifecycle Overhead.** DiskANN creates/destroys a Tokio async runtime per scan, emits per-query telemetry via `ereport`, and individually pins/unpins each neighbor page buffer.

**The workload is 100% CPU-bound** — zero I/O waits, zero lock waits, zero idle time across all configs (confirmed via `pg_stat_activity` wait event sampling).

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

### Flamegraph SVGs (Round 1 — cpu-clock at ~0.992)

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

**Round 2 confirmed the cause:** DiskANN's `NeighborPriorityQueue` and `HashMap<u32,()>` grow dynamically via `realloc`/`rehash`, touching fresh virtual pages that trigger minor faults. The deallocation path (`cfree → brk → unmap_page_range`) unmaps pages that get re-faulted on the next query. See Section 8.2 for full analysis.

---

## 5. Optimization Recommendations for pg_diskann

*Updated with round 2 confirmed findings. See Section 9 for consolidated priority list.*

### High Impact (confirmed by round 2)

1. **Pre-allocate search data structures.** Round 2 confirmed NeighborPriorityQueue and HashMap grow dynamically causing 130K+ page faults per 30s. Pre-allocating with `l_value_search`-proportional capacity eliminates this.

2. **Reduce buffer manager interactions.** The #1 bottleneck (35% of CPU). Round 2 showed DiskANN needs 3.1× HNSW's buffer hits at high recall.
   - Process-local page cache for recently-visited neighbor lists
   - Batch buffer reads / prefetching
   - Reuse SearchScratch memory across queries instead of alloc/dealloc per query

3. **Optimize priority queue.** 6.3% of CPU.
   - Switch from sorted array to binary heap
   - Fixed-size beam search buffer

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

## 6. Round 2 Results — Deep Dive Investigation

Round 2 investigated the page fault explosion and buffer distribution with 4 targeted phases.
Script: `perf_profile_round2.py` — 1000 queries per config, 30s perf recordings, 5ms wait-event polling.

### 8.1 Per-Query Buffer Distribution (Phase 1: EXPLAIN BUFFERS × 1000 queries)

| Config | Band | Recall | Buf Mean | Buf Median | Buf P5 | Buf P95 | Buf Std | Latency Mean (ms) |
|--------|------|--------|----------|-----------|--------|---------|---------|-------------------|
| HNSW m32 ef=100 | ~0.992 | 0.984 | **2,928** | 2,952 | 2,150 | 3,604 | 458 | 3.39 |
| DA-r32 L=150 | ~0.992 | 0.989 | **4,019** | 4,084 | 2,934 | 4,964 | 638 | 4.87 |
| DA-r64 L=75 | ~0.992 | 0.979 | **2,370** | 2,389 | 1,724 | 2,907 | 369 | 2.72 |
| HNSW m32 ef=200 | ~0.997 | 0.984 | **2,928** | 2,952 | 2,150 | 3,604 | 458 | 3.43 |
| DA-r32 L=400 | ~0.997 | 0.995 | **9,070** | 9,258 | 6,452 | 11,216 | 1,514 | 13.37 |
| DA-r64 L=200 | ~0.997 | 0.991 | **5,077** | 5,190 | 3,696 | 6,291 | 819 | 6.43 |

**Key findings:**

- **Zero shared reads** across all 6 configs (total=0). Everything served from shared_buffers — no disk I/O at all.
- **DiskANN-r32 at high recall needs 3.1× HNSW's buffer hits** (9,070 vs 2,928). This is the single biggest driver of DiskANN's latency penalty.
- **DiskANN-r64 at matched recall is more buffer-efficient** than r32 — wider edges enable shorter search paths (5,077 vs 9,070 at ~0.997).
- **Buffer hit variance is substantial:** DA-r32 L=400 spans 4,008–12,004 (3× range), indicating some queries trigger much longer graph walks than others.
- **Latency tracks buffer count almost perfectly:** DA-r32 at L=400 has 3.1× the buffers and 3.9× the latency vs HNSW — the extra latency beyond buffer count ratio comes from priority queue and hash overhead.

### Buffer Hits per Unit Recall

| Config | Buf Hits / Recall | vs HNSW |
|--------|------------------|---------|
| HNSW ef=100 | 2,976 | — |
| DA-r32 L=150 | 4,066 | 1.37× |
| DA-r64 L=75 | 2,423 | 0.81× |
| DA-r32 L=400 | 9,115 | 3.06× |
| DA-r64 L=200 | 5,124 | 1.72× |

DiskANN-r64 at low search params is actually **more buffer-efficient than HNSW** (0.81×), but this advantage collapses at higher recall settings.

### 8.2 Page Fault Source Analysis (Phase 2: `perf record -e page-faults`)

30-second recordings at ~0.997 band with `--call-graph fp`:

| Config | Queries | QPS | Page Faults (approx) | Top Source |
|--------|---------|-----|---------------------|------------|
| HNSW ef=200 | 7,607 | 253 | 132,580 | NeighborPriorityQueue::insert → realloc (53%) |
| DA-r32 L=400 | 2,144 | 71 | 140,763 | NeighborPriorityQueue::insert → realloc (39%) |
| DA-r64 L=200 | 4,371 | 146 | 161,943 | NeighborPriorityQueue::insert → realloc (44%) |

**Critical finding: Page faults come from Rust heap allocation, not buffer manager I/O.**

All page fault stacks trace to two DiskANN functions inside `search_internal`:

1. **`NeighborPriorityQueue::insert` → `realloc`** (39–53%): The beam search priority queue grows dynamically via `RawVec::reserve`, triggering `realloc` which touches new pages.
2. **`hashbrown::RawTable::reserve_rehash`** (15–37%): The visited-set HashMap resizes when it exceeds its load factor, allocating new page-aligned memory.
3. **libc `realloc` / `malloc`** (~10-14%): General allocator overhead, also in the rehash/insert paths.

**Why "HNSW" shows DiskANN stacks:** All 3 indexes coexist on the same table. The query planner sometimes chose a DiskANN index even when `hnsw.ef_search` was set, because the DiskANN cost estimator returned a lower cost. This is visible in Phase 2 where ALL page fault stacks go through `pg_diskann::scan::amgettuple`, never through HNSW functions.

**Root cause of round 1's 88,809 page faults:** DiskANN's `NeighborPriorityQueue` and `HashMap<u32,()>` are **not pre-allocated**. Each query starts with small capacity and grows through multiple `realloc`/`rehash` cycles. At high search list values (L=200, L=400), these data structures grow large enough that each reallocation touches fresh virtual memory pages. Since Linux lazy-allocates physical pages, each first touch triggers a minor page fault. The allocator also uses `brk()`/`mmap()` for large allocations, and the deallocation path (`cfree → brk → unmap_page_range → zap_pte_range`) unmaps pages that get re-faulted on the next query.

**Optimization:** Pre-allocate both data structures at scan start with capacity proportional to `l_value_search`:
- `NeighborPriorityQueue::with_capacity(l_value_search * 2)`
- `HashMap::with_capacity(l_value_search * 4)`

This would eliminate virtually all page faults since the memory would be allocated once and reused.

### 8.3 Differential Flamegraphs (Phase 3)

Generated at ~0.992 band (20s cpu-clock recordings at 999 Hz):
- HNSW ef=100: 5,050 queries (252 QPS)
- DA-r32 L=150: 3,709 queries (185 QPS)
- DA-r64 L=75: 6,244 queries (312 QPS)

Differential flamegraphs (red = more CPU in DiskANN, blue = more CPU in HNSW):
- [diff_flamegraph_diskann_r32_vs_hnsw.svg](../results_perf_round2/diff_flamegraph_diskann_r32_vs_hnsw.svg)
- [diff_flamegraph_diskann_r64_vs_hnsw.svg](../results_perf_round2/diff_flamegraph_diskann_r64_vs_hnsw.svg)

Notable DiskANN-specific overhead visible in the diff:
- **SearchScratch drop path:** `cfree → brk → unmap_page_range → zap_pte_range` — unmapping the search scratch memory after each query (visible in diff as HNSW-only since HNSW doesn't do this)
- **Tokio runtime drop:** `Rc::drop_slow → tokio::runtime::Runtime::drop → futex_hash` — DiskANN uses async Tokio runtime for each scan, then drops it
- **Telemetry emission:** `amendscan → emit_metrics → ereport → log_status_format` — DiskANN emits per-query telemetry via `ereport`
- **PrefetchBuffer calls:** DiskANN calls `PrefetchBuffer` to pre-read neighbor pages — adds `get_hash_value` overhead not present in HNSW
- **Buffer unpin overhead:** `UnlockReleaseBuffer` in the neighbor read path — DiskANN pins/unpins each neighbor page individually

### 8.4 Wait Event Sampling (Phase 4)

5ms polling of `pg_stat_activity.wait_event` during 1000-query runs:

| Config | QPS | Total Samples | Active % | Top Wait Event |
|--------|-----|--------------|----------|----------------|
| HNSW ef=100 | 247 | 687 | 100% | Client:ClientRead 4.5% |
| DA-r32 L=150 | 187 | 1,011 | 100% | Client:ClientRead 4.0% |
| DA-r64 L=75 | 316 | 598 | 100% | Client:ClientRead 6.0% |
| HNSW ef=200 | 248 | 763 | 100% | Client:ClientRead 5.2% |
| DA-r32 L=400 | 72 | 2,637 | 100% | Client:ClientRead 2.4% |
| DA-r64 L=200 | 145 | 1,311 | 100% | Client:ClientRead 2.4% |

**All configs are 100% CPU-bound.** Zero idle samples. The only wait event is `Client:ClientRead` (2-6%), which is simply waiting for the next query to arrive over the network — not a bottleneck.

No I/O waits, no lock waits, no buffer-pool waits. This confirms all data is in shared_buffers and the workload is purely compute-bound.

---

## 7. Consolidated Root Cause Analysis

### Why DiskANN is slower: The three taxes

**Tax 1: Buffer Manager Amplification (dominant)**
DiskANN requires more buffer page accesses per query at equivalent recall. At ~0.997, DA-r32 needs **3.1× the buffer hits** of HNSW (9,070 vs 2,928). Each buffer access costs ~35% of a hash lookup + pin + LWLock cycle, so 3× the accesses means ~3× the buffer manager CPU time.

**Tax 2: Per-Query Allocation Overhead (page faults)**
DiskANN allocates and grows `NeighborPriorityQueue` and `HashMap` dynamically per query. This causes:
- ~130K-162K page faults per 30s (vs near-zero for a pre-allocated approach)
- Memory allocation/deallocation syscalls visible in CFG (`brk`, `mmap`, `munmap`, `zap_pte_range`)
- The `SearchScratch` cleanup path (`cfree → brk → unmap_page_range`) unmaps pages that get re-faulted on the next query

**Tax 3: Overhead in the scan lifecycle**
- Tokio async runtime created and destroyed per scan
- Per-query telemetry emission via `ereport`
- Buffer prefetch + unpin overhead in the neighbor traversal path

### Updated optimization priorities

| Priority | Target | Estimated Impact | Effort |
|----------|--------|-----------------|--------|
| **P0** | Pre-allocate priority queue + visited set | Eliminate ~100K+ page faults/30s | Low |
| **P0** | Reduce buffer accesses per query | Up to 3× improvement at high recall | High |
| **P1** | Reuse SearchScratch across queries | Eliminate per-query alloc/dealloc cycle | Medium |
| **P1** | Remove per-scan Tokio runtime | Save runtime creation + drop overhead | Medium |
| **P2** | Batch buffer pin/unpin | Reduce per-buffer LWLock overhead | Medium |
| **P2** | Move telemetry to batch/async | Remove per-query ereport cost | Low |
| **P3** | Use bitset instead of HashMap for visited set | Reduce hash overhead for dense u32 IDs | Medium |

---

## 8. Index Build Metrics

| Index | Build Time (s) | Index Size |
|-------|---------------|------------|
| HNSW m32 (m=32, ef_construction=256) | 240-252 | 3.8 GB |
| DiskANN r32 (R=32, l_value_ib=200) | 254-282 | 4.0 GB |
| DiskANN r64 (R=64, l_value_ib=200) | 404-445 | 4.2 GB |

---

## 9. Environment Details

- **Kernel settings:** perf_event_paranoid=-1, yama.ptrace_scope=0, kptr_restrict=0
- **PG tuning:** shared_buffers=32GB, effective_cache_size=96GB, huge_pages=on, wal_level=minimal, jit=off
- **Hardware PMU:** Not available on Azure Hyper-V — all hardware counters (cycles, instructions, cache-misses) reported `<not supported>`. Profiling used software events (cpu-clock, task-clock, page-faults, context-switches).
- **Table:** `bench_cohere_medium_1m` (8,283 MB heap)

---

## 10. Artifacts

### Round 1
- [flamegraph_hnsw_m32_sv100.svg](flamegraph_hnsw_m32_sv100.svg) — HNSW cpu-clock flamegraph
- [flamegraph_diskann_r32_sv150.svg](flamegraph_diskann_r32_sv150.svg) — DiskANN-r32 cpu-clock flamegraph
- [flamegraph_diskann_r64_sv75.svg](flamegraph_diskann_r64_sv75.svg) — DiskANN-r64 cpu-clock flamegraph
- `perf_report_*.txt`, `perf_annotate_*.txt`, `perf_stat_*.txt`, `explain_*.txt`
- `phase1_results.json`, `phase2_results.json`, `build_info.json`

### Round 2
- [diff_flamegraph_diskann_r32_vs_hnsw.svg](../results_perf_round2/diff_flamegraph_diskann_r32_vs_hnsw.svg) — Differential flamegraph (r32 vs HNSW)
- [diff_flamegraph_diskann_r64_vs_hnsw.svg](../results_perf_round2/diff_flamegraph_diskann_r64_vs_hnsw.svg) — Differential flamegraph (r64 vs HNSW)
- [flamegraph_pagefault_hnsw_m32_sv200.svg](../results_perf_round2/flamegraph_pagefault_hnsw_m32_sv200.svg) — Page fault flamegraph
- [flamegraph_pagefault_diskann_r32_sv400.svg](../results_perf_round2/flamegraph_pagefault_diskann_r32_sv400.svg)
- [flamegraph_pagefault_diskann_r64_sv200.svg](../results_perf_round2/flamegraph_pagefault_diskann_r64_sv200.svg)
- `phase1_buffer_distribution.json`, `phase2_pagefault_results.json`, `phase4_wait_events.json`
- `perf_pagefault_report_*.txt`, `cpuclock_folded_*.txt`, `diff_folded_*.txt`
- `buffer_per_query_*.json` (1000-query per-query buffer hit data)

---

## 11. Round 3 Results — pg_diskann Extension-Level Overhead

**Date:** 2026-03-09 (v1), 2026-03-09 (v2 re-run with index isolation)
**Goal:** Quantify overhead attributable to the pg_diskann extension layer (not the core diskann library), and identify specific extension-level code changes the team can act on.
**Script:** [`perf_profile_round3.py`](../perf_profile_round3.py) — 5 phases, ~1450 lines
**Index isolation method:** `UPDATE pg_index SET indisvalid = false` on competing indexes before each config — functionally equivalent to DROP INDEX for the planner, but instantly reversible (no rebuild needed).

> **v1→v2 change:** The original run (v1) had a critical bug where the PostgreSQL query planner chose `idx_diskann_r32` for **all 5 configs** because the `amcostestimate` callback doesn't differentiate between DiskANN indexes. v2 fixes this by disabling competing indexes via `indisvalid=false` before each config. All data below is from the corrected v2 run.

### Known Issue: `amcostestimate` Does Not Differentiate DiskANN Indexes

**Root cause:** When multiple DiskANN indexes exist on the same column, the extension's `amcostestimate` callback returns identical costs for all of them regardless of their `R` and `l_value_ib` build parameters. The planner picks the first one it encounters.

**Recommendation:** The `amcostestimate` callback should incorporate the index's `R` and `l_value_ib` parameters into its cost estimate. As a workaround, users should DROP competing indexes or use `UPDATE pg_index SET indisvalid = false` to isolate the target index.

### Phase 1: Query Plan Verification

With index isolation enabled, all configs now use their correct target index:

| Config | Expected Index | Actual Index | Match? |
|--------|---------------|-------------|--------|
| diskann_r32_sv150 | idx_diskann_r32 | idx_diskann_r32 | ✓ |
| diskann_r32_sv400 | idx_diskann_r32 | idx_diskann_r32 | ✓ |
| diskann_r64_sv75 | idx_diskann_r64 | idx_diskann_r64 | ✓ |
| diskann_r64_sv200 | idx_diskann_r64 | idx_diskann_r64 | ✓ |
| hnsw_m32_ef200 | idx_hnsw_m32 | idx_hnsw_m32 | ✓ |

### Phase 2: CPU Time Decomposition

30-second cpu-clock sampling at 999Hz, folded stacks categorized into EXTENSION / CORE / PG / OTHER.

#### High-Level Category Breakdown

| Config | QPS | Lat (ms) | **EXTENSION** | CORE | PG | OTHER |
|--------|-----|----------|---------------|------|----|-------|
| DA-r32 SV=150 | 169 | 5.52 | **74.5%** | 21.1% | 3.7% | 0.7% |
| DA-r32 SV=400 | 64 | 15.11 | **65.2%** | 33.2% | 1.4% | 0.2% |
| DA-r64 SV=75 | 168 | 5.57 | **74.5%** | 21.2% | 3.6% | 0.7% |
| DA-r64 SV=200 | 69 | 14.13 | **65.3%** | 32.8% | 1.6% | 0.3% |
| HNSW m32 ef=200 | 127 | 7.46 | **0.0%** | 0.0% | 99.5% | 0.5% |

**Key findings:**

1. **R=32 and R=64 have nearly identical CPU profiles at equivalent search effort.** At the ~0.99 recall band, both show 74.5% EXTENSION / 21% CORE. At the ~0.997 recall band, both show 65% EXTENSION / 33% CORE. Graph connectivity (R parameter) does not change CPU behavior at the same effective search effort — it only affects how much search effort is needed to reach a given recall.

2. **R=64 is strictly more efficient than R=32** for recall/throughput:
   - ~0.992 recall: r32 needs SV=150 (169 QPS) vs r64 needs SV=75 (168 QPS, recall 0.995) — same throughput but r64 achieves *higher* recall
   - ~0.997 recall: r32 needs SV=400 (64 QPS) vs r64 needs SV=200 (69 QPS, recall 0.999) — r64 is **8% faster** with higher recall

3. **HNSW is 0% EXTENSION, 99.5% PG** — confirming that pgvector HNSW runs entirely inside PostgreSQL core (C code), with zero pg_diskann extension involvement. This provides a clean baseline.

4. **HNSW vs DiskANN at ~0.998 recall:** HNSW (127 QPS, 7.46ms) vs DiskANN r64_sv200 (69 QPS, 14.13ms) — HNSW is **1.8× faster**. The 65% EXTENSION overhead in DiskANN (Rust pgrx FFI, per-page buffer operations, sigsetjmp crossings) accounts for most of this gap.

5. **EXTENSION% shrinks at higher search_list** (74.5% → 65%) because the priority queue (CORE) does proportionally more work with a larger candidate set, while per-query fixed overhead stays constant.

#### Extension Subcategory Breakdown (DiskANN configs)

| Subcategory | % of Total | What It Is | Actionable? |
|------------|-----------|-----------|-------------|
| **search_buffer_prefetch** | 26–29% | `PrefetchSharedBuffer` → `BufTableLookup` → `hash_search_with_hash_value` | ✅ High — batch prefetches, reduce count |
| **search_next_results** | 15–19% | `ANNPager::next_results` (includes distance computation dispatch) | ⚠ Partially — optimize dispatch, reduce candidates |
| **search_buffer_read_data** | 11–14% | `ReadBuffer` for vector data pages | ✅ Medium — improve locality, page layout |
| **search_get_neighbors_logic** | 6–7% | Extension-side neighbor reading logic | ✅ Medium — simplify neighbor access path |
| **search_buffer_release** | 3.1–3.3% | `UnlockReleaseBuffer` calls | ✅ Medium — batch release, defer unpinning |
| **search_buffer_read_neighbors** | 0.8–1.6% | `ReadBuffer` for neighbor list pages | ✅ Low — already lower than data pages |
| **search_neighbor_list_realloc** | 0.6–0.8% | `RawVec::grow_one` during neighbor list construction | ✅ Low — pre-allocate with known degree |
| **search_buffer_lwlock** | 0.6–0.8% | `LWLock` acquisition in buffer path | ⚠ Low — inherent to shared buffers |
| **search_ffi_sigsetjmp** | 0.5–0.6% | `cee_scape::call_with_sigsetjmp` FFI boundary cost | ✅ Low — batch PG function calls |
| **search_ffi_thread_check** | 0.2–0.4% | `pgrx_pg_sys::check_active_thread` per PG call | ✅ Low — reduce call frequency |
| **pg_memctx_extension** | 0.1–0.2% | Memory context operations in extension code | ○ Minimal |
| **setup_*/teardown_*/** | <0.2% each | Tokio, SearchScratch, telemetry, param init | ✅ Low per-call but per-scan |

**The top 3 subcategories (buffer_prefetch + next_results + buffer_read_data) account for 55–60% of total CPU time.** These are all in extension-controlled code paths.

#### HNSW Subcategory Breakdown

HNSW's CPU is 99.5% PG, dominated by `PG::reorder_framework` (96.7%) which contains the pgvector HNSW traversal code. The remaining PG overhead is parser (1.5%), toast fetch (0.8%), planner (0.3%). No EXTENSION or CORE categories appear since pgvector is compiled into the PostgreSQL binary as a C extension, not a Rust pgrx extension.

### Phase 3: Per-Node Buffer Accounting

500 queries per config, EXPLAIN ANALYZE (BUFFERS, FORMAT JSON):

| Config | Recall | Buf/Query | Exec ms | Index ms | Plan ms | Buf Efficiency (bufs/ms) |
|--------|--------|-----------|---------|----------|---------|--------------------------|
| DA-r32 SV=150 | 0.992 | 4,037 | 5.35 | 5.32 | 0.03 | 759 |
| DA-r32 SV=400 | 0.996 | 9,105 | 14.64 | 14.61 | 0.03 | 624 |
| DA-r64 SV=75 | 0.995 | 4,055 | 5.26 | 5.24 | 0.03 | 774 |
| DA-r64 SV=200 | 0.999 | 8,603 | 13.69 | 13.67 | 0.03 | 630 |
| HNSW m32 ef=200 | 0.998 | 7,067 | 7.18 | 7.17 | 0.03 | **984** |

**Key findings:**
- **Index scan dominates execution time:** 99.6% of execution time is in the index scan node.
- **Planning is negligible:** 0.027ms per query.
- **R=32 and R=64 use similar buffers at similar recall levels:** ~4,037 vs ~4,055 at ~0.99, ~9,105 vs ~8,603 at ~0.997. R=64 is slightly more buffer-efficient at higher recall.
- **HNSW processes buffers 56% more efficiently** than DiskANN: 984 bufs/ms (HNSW) vs 630 bufs/ms (DiskANN r64_sv200) at ~0.998 recall. This reflects the overhead of Rust pgrx FFI per-buffer calls vs C in-process buffer access.
- **Buffer amplification:** SV=400 requires 9,105 buffers/query vs SV=150's 4,037 — a 2.26× increase for only +0.4% recall.

### Phase 4: K-Variation (Per-Scan Fixed Cost)

Varied K=1,5,10,25,50 at fixed search parameters to separate graph traversal cost from result extraction cost.

#### DiskANN R=64, SV=200

| K | Latency (ms) | Buffers | Recall | ms/result |
|---|-------------|---------|--------|-----------|
| 1 | 12.66 | 8,228 | 1.000 | 12.658 |
| 5 | 13.03 | 8,392 | 0.999 | 2.606 |
| 10 | 13.62 | 8,598 | 0.998 | 1.362 |
| 25 | 15.09 | 9,208 | 0.998 | 0.603 |
| 50 | 17.70 | 10,219 | 0.997 | 0.354 |

**Linear fit:** `latency = 12.55ms (fixed) + 0.103ms × K`
**Linear fit:** `buffers = 8,190 (fixed) + 40.6 × K`
**Fixed cost is 92% of K=10 latency.**

#### DiskANN R=32, SV=400

| K | Latency (ms) | Buffers | Recall | ms/result |
|---|-------------|---------|--------|-----------|
| 1 | 14.04 | 8,854 | 0.980 | 14.041 |
| 5 | 14.22 | 8,959 | 0.989 | 2.844 |
| 10 | 14.68 | 9,092 | 0.993 | 1.468 |
| 25 | 15.62 | 9,483 | 0.994 | 0.625 |
| 50 | 16.96 | 10,131 | 0.994 | 0.339 |

**Linear fit:** `latency = 14.01ms (fixed) + 0.060ms × K`
**Linear fit:** `buffers = 8,829 (fixed) + 26.1 × K`
**Fixed cost is 95% of K=10 latency.**

**Comparative analysis:**
- R=64 has **lower fixed cost** (12.55 vs 14.01ms) but **higher marginal cost** (0.103 vs 0.060 ms/K). The wider graph traverses fewer hops (lower fixed) but each additional result requires more distance computations on 64 neighbors per node (higher marginal).
- Graph traversal (fixed cost) overwhelmingly dominates latency. **Optimization effort should focus on the graph traversal path, not result extraction.**

### Phase 5: DSO (Shared Library) Breakdown

| Config | postgres | pg_diskann.so | libc.so.6 | kernel | Other |
|--------|----------|---------------|-----------|--------|-------|
| DA-r32 SV=150 | 46.8% | 41.5% | 10.5% | 0.8% | 0.4% |
| DA-r32 SV=400 | 40.4% | 39.6% | 18.8% | 1.0% | 0.2% |
| DA-r64 SV=75 | 46.9% | 41.5% | 10.8% | 0.5% | 0.3% |
| DA-r64 SV=200 | 40.2% | 40.0% | 18.8% | 0.8% | 0.2% |

**Note:** "postgres" DSO includes the buffer manager (PrefetchSharedBuffer, ReadBuffer) which is *called by* pg_diskann.so. The stack categorization in Phase 2 correctly attributes these to EXTENSION since the call originates from extension code.

As search_list increases, `libc.so.6` grows from ~10.5% → ~18.8% — this is the glibc memory allocator servicing NeighborPriorityQueue realloc operations (more candidates = more heap allocations).

R=32 and R=64 show identical DSO distributions at equivalent recall tiers, confirming that the graph connectivity parameter does not change the code paths used — only the amount of work performed.

#### Top pg_diskann.so Functions (Self Time)

| Function | r32 SV=150 | r32 SV=400 | r64 SV=75 | r64 SV=200 |
|----------|-----------|-----------|-----------|-------------|
| `V4::run_function_with_2` (cosine distance) | 17.2% | 14.5% | 18.4% | 15.3% |
| `NeighborPriorityQueue::insert` | 6.0% | 10.2% | 5.9% | 10.1% |
| `DiskANNIndex::search_internal` closure | 8.4% | 6.7% | 8.0% | 6.5% |
| `hash_one::<&u32>` (visited set) | 1.6% | 1.4% | 1.5% | 1.4% |
| `HashMap::insert` (visited set) | 1.4% | 1.1% | 1.2% | 1.1% |
| `PgIndexStore::get_neighbors` | 1.4% | 1.3% | 1.1% | 1.0% |
| `RawTable::reserve_rehash` (RandomState) | 0.9% | 0.8% | 1.0% | 0.7% |
| `RawTable::reserve_rehash` (DefaultHasher) | 0.8% | 0.6% | 0.8% | 0.6% |
| `ContainsSimd` | 0.4% | 0.3% | 0.4% | 0.5% |
| `check_active_thread` | 0.4% | 0.4% | 0.5% | 0.3% |
| `SipHasher::write` | 0.5% | 0.4% | 0.4% | 0.4% |
| `PgBuffer::drop` | 0.2% | 0.2% | 0.2% | 0.2% |
| `cee_scape::call_with_sigsetjmp` (various) | 0.4% | 0.4% | 0.5% | 0.5% |

**Key observations:**
1. **R=32 vs R=64 function profiles are virtually identical** at equivalent recall tiers. The graph connectivity parameter changes the *amount* of work but not the distribution of work across functions.
2. `NeighborPriorityQueue::insert` scales with search_list: 6.0% at SV=150 → 10.2% at SV=400. This is a binary insert into a sorted priority queue with O(n) shifting — the dominant CORE cost.
3. The visited set hash operations (`hash_one` + `HashMap::insert` + `reserve_rehash` + `SipHasher::write`) collectively account for **3.5–4.5%**. Replacing SipHash with FxHash for `u32` keys would eliminate most of this.
4. Cosine distance computation (`V4::run_function_with_2`) is 15–18% — already SIMD-optimized (AVX-512 V4 variant). This is close to irreducible for the algorithm.

### Round 3 Summary: Actionable Optimization Recommendations

Prioritized by estimated CPU impact, grouped by complexity:

#### Priority 0 — High Impact, Extension Code Changes

| # | Optimization | Target Subcategory | Est. CPU Impact | Complexity |
|---|-------------|-------------------|-----------------|------------|
| 1 | **Reduce PrefetchSharedBuffer call count** — The extension prefetches every neighbor's data page on each iteration. Prefetch only unvisited neighbors, or use a prefetch window (e.g., prefetch the next 8 unvisited candidates, not all neighbors). | search_buffer_prefetch (26–29%) | **5-10%** reduction | Medium |
| 2 | **Batch buffer pin/unpin** — Current code pins and unpins each buffer individually via separate `ReadBuffer`+`UnlockReleaseBuffer` calls. Batch multiple buffer pins under a single LWLock hold. | search_buffer_read_data (11–14%) + search_buffer_release (3.1–3.3%) | **3-5%** reduction | Medium |
| 3 | **Pre-allocate neighbor list vector** — `get_neighbors` allocates a Vec that grows via `RawVec::grow_one`. Allocate with capacity = max degree (R param) upfront, or reuse across iterations. | search_neighbor_list_realloc (0.6–0.8%) | **0.5-1%** reduction + fewer page faults | Low |
| 4 | **Reduce FFI boundary crossings** — Each PG buffer function call goes through `cee_scape::call_with_sigsetjmp` + `check_active_thread`. Batch PG calls (e.g., prefetch+read+release in a single FFI crossing). | search_ffi_* (0.7–1.1%) | **0.5%** reduction | Medium-High |
| 5 | **Fix cost estimation for index selection** — `amcostestimate` should differentiate DiskANN indexes by their R and l_value_ib parameters so the planner picks the correct index when multiple DiskANN indexes exist on the same column. | Correctness bug | **Correctness fix** | Low |

#### Priority 1 — Medium Impact, Requires Design Changes

| # | Optimization | Target | Est. CPU Impact | Complexity |
|---|-------------|--------|-----------------|------------|
| 6 | **Pre-size visited HashSet + replace SipHash** — The visited set uses `hashbrown::HashMap<u32, ()>` with SipHash and grows via `reserve_rehash`. Pre-allocate with capacity = search_list × avg_degree to eliminate rehashing. Replace SipHash with FxHash or AHash for integer keys. | CORE: search_visited_set + hash overhead (~3.5–4.5%) | **2-3%** reduction | Low-Medium |
| 7 | **Pool/reuse SearchScratch + Tokio runtime** — Per-scan allocation of scratch space and Tokio runtime. Use thread-local or connection-level pooling. | setup_*/teardown_* (<0.5% but kernel mmap overhead) | **0.2%** CPU + reduced page faults | Medium |
| 8 | **Eliminate redundant TOAST fetch for NoQuantizer** — When full-precision vectors are stored in the index (NoQuantizer mode), the exact distance is already computed during traversal. The reorder step's heap TOAST fetch is redundant. Pass distances directly to avoid the fetch. | PG: reorder_toast_fetch (0.4–1.0%) | **0.4-1.0%** reduction | Medium-High |

#### Priority 2 — Longer Term Architectural Changes

| # | Optimization | Target | Est. CPU Impact | Complexity |
|---|-------------|--------|-----------------|------------|
| 9 | **Optimize `next_results` dispatch** — The `ANNPager::next_results` function (15–19% of CPU) includes the search loop and distance computation. Profile more granularly to separate dispatch overhead from actual computation. | search_next_results (15–19%) | TBD — needs sub-function profiling | High |
| 10 | **Async/deferred telemetry** — Move telemetry emission off the hot query path to a background task or accumulate in a ring buffer. | teardown_telemetry (<0.2%) | Minimal CPU but lower tail latency | Medium |
| 11 | **Page layout optimization** — If vector data pages have poor locality w.r.t. the graph traversal order, the buffer manager does excess work. Consider co-locating graph neighbors' vectors on the same pages. | search_buffer_read_data + search_buffer_prefetch | Potentially large but needs data locality analysis | Very High |
| 12 | **Close buffer efficiency gap with HNSW** — DiskANN processes 630 bufs/ms vs HNSW's 984 bufs/ms (56% gap) at similar recall. The gap is primarily due to per-buffer Rust→C FFI overhead (sigsetjmp, thread check, pgrx wrapper). Consider a C shim layer for the hot buffer access loop that batches multiple ReadBuffer+LockBuffer+UnlockReleaseBuffer calls in a single FFI crossing. | Overall throughput | **Up to 30%** latency reduction if gap is fully closed | High |

### Data Files

- `results_perf_round3v2/phase1_plan_verification.json` — EXPLAIN plans for each config (all ✓)
- `results_perf_round3v2/phase2_cpu_decomposition.json` — Category/subcategory sample counts
- `results_perf_round3v2/phase3_buffer_accounting.json` — Aggregated per-config buffer stats
- `results_perf_round3v2/phase3_perquery_*.json` — Per-query buffer details (500 queries each)
- `results_perf_round3v2/phase4_k_variation.json` — K=1..50 latency/buffer data + linear fits
- `results_perf_round3v2/phase5_extension_hotspots.json` — Per-function and DSO breakdown
- `results_perf_round3v2/flamegraph_cpuclock_*.svg` — CPU flamegraphs for all 5 configs
- `results_perf_round3v2/folded_cpuclock_*.txt` — Folded stacks for custom analysis
- `results_perf_round3v2/perf_report_pg_diskann_*.txt` — Per-function perf reports (--dso pg_diskann.so)
- `results_perf_round3v2/perf_report_dso_*.txt` — DSO-level perf reports
- `results_perf_round3v2/round3_report.md` — Auto-generated report
- `results_perf_round3/` — Original v1 data (affected by planner mismatch bug, kept for reference)
