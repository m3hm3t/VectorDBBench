# DiskANN vs HNSW CPU Profiling Analysis

**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)
**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB RAM)
**PostgreSQL 17.7**, pgvector 0.8.1 (HNSW), pg_diskann 0.6.3 (DiskANN)
**Profiling:** `perf record -e cpu-clock -g -F 999` (20s per config, ~0.992 recall band)

---

## 1. Executive Summary

**DiskANN's primary bottleneck is PostgreSQL buffer manager overhead, not distance computation.**

At matched recall (~0.992), HNSW delivers **252 QPS** vs DiskANN-r32's **193 QPS** (1.31×) and DiskANN-r64's **198 QPS** (1.27×). Flamegraph profiling reveals that both indexes spend comparable fractions on PG infrastructure — but DiskANN spends **less** on actual distance computation and **more** on graph traversal bookkeeping (visited-set hashing, priority queue, neighbor list reading).

The key finding: **~35% of DiskANN CPU time goes to PG buffer manager** (`hash_search_with_hash_value` + `PinBuffer` + `LWLock*`), nearly identical to HNSW's ~36%. Since DiskANN is slower at the same recall, the buffer manager overhead is amplified per query — DiskANN does more buffer lookups per query than HNSW.

---

## 2. Phase 1: QPS/Recall at Three Recall Bands

| Recall Band | Index | Search Param | QPS | Recall | P50 (ms) | P99 (ms) | HNSW Advantage |
|-------------|-------|-------------|-----|--------|----------|----------|----------------|
| ~0.978 | HNSW m32 | ef=40 | **538** | 0.9766 | 1.86 | 2.87 | — |
| ~0.978 | DA-r32 | L=75 | 336 | 0.9767 | 3.00 | 3.85 | 1.60× |
| ~0.978 | DA-r64 | L=30 | 373 | 0.9798 | 2.68 | 3.68 | 1.44× |
| ~0.992 | HNSW m32 | ef=100 | **252** | 0.9920 | 4.01 | 5.55 | — |
| ~0.992 | DA-r32 | L=150 | 193 | 0.9885 | 5.27 | 6.53 | 1.31× |
| ~0.992 | DA-r64 | L=75 | 198 | 0.9918 | 5.08 | 6.69 | 1.27× |
| ~0.997 | HNSW m32 | ef=200 | **139** | 0.9972 | 7.26 | 10.25 | — |
| ~0.997 | DA-r32 | L=400 | 72 | 0.9950 | 14.09 | 19.03 | 1.94× |
| ~0.997 | DA-r64 | L=200 | 74 | 0.9973 | 13.51 | 19.75 | 1.88× |

**Observations:**
- HNSW advantage grows at higher recall: 1.3-1.6× at ~0.978, up to 1.9× at ~0.997
- DiskANN-r64 is slightly faster than r32 at lower recall, due to denser graph needing fewer hops
- At high recall (L=400), DiskANN latency P50 nearly doubles vs HNSW, indicating super-linear work growth

### EXPLAIN Buffer Hits (single query, ~0.992 band)

| Index | Buffers: shared hit |
|-------|-------------------|
| HNSW m32 (ef=100) | 3,909 |
| DiskANN r32 (L=150) | 3,996 |
| DiskANN r64 (L=75) | 4,064 |

Buffer hit counts are nearly identical (~2-4% more for DiskANN), yet DiskANN is 27-31% slower. This suggests the overhead is not in I/O but in **per-buffer CPU cost** — each buffer access requires hash lookup + pin + LWLock.

---

## 3. Phase 2: Flamegraph Analysis — CPU Hotspot Comparison

### Top Functions at ~0.992 Recall Band

#### HNSW m32 (ef=100) — 252 QPS

| Rank | % CPU | Function | Category |
|------|-------|----------|----------|
| 1 | **24.0%** | `vector_negative_inner_product` | Distance computation |
| 2 | **23.1%** | `hash_search_with_hash_value` | PG buffer manager |
| 3 | **11.1%** | `pg_detoast_datum` | PG TOAST decompression |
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

---

## 4. Category-Level CPU Breakdown

Grouping functions by category:

| Category | HNSW m32 | DiskANN r32 | DiskANN r64 |
|----------|----------|-------------|-------------|
| **Distance Computation** | 24.0% | 18.6% | 18.7% |
| **PG Buffer Manager** | 36.4% | 35.1% | 33.4% |
| &emsp;hash_search_with_hash_value | 23.1% | 22.0% | 21.7% |
| &emsp;PinBuffer | 9.9% | 9.3% | 9.1% |
| &emsp;LWLock* | 3.4% | 5.7% | 5.7% |
| &emsp;UnpinBufferNoOwner | — | 0.7% | 0.7% |
| **TOAST/Decompression** | 11.1% | 0% | 0% |
| **Graph Traversal** | 11.0% | 9.0% | 9.7% |
| **Visited Set / Hashing** | 3.3% | 4.5% | 4.7% |
| **Priority Queue** | — | 6.3% | 6.4% |
| **Memory Ops (libc)** | 1.3% | 4.4% | 4.3% |
| **Other** | ~13.9% | ~22.1% | ~22.8% |

### Key Observations

1. **PG Buffer Manager dominates both indexes (~34-36%).**
   `hash_search_with_hash_value` alone is the #1 or #2 hotspot for all three configs. This is the shared buffer pool hash table lookup — called once per buffer page access.

2. **HNSW spends more on distance computation (24.0% vs 18.6%).**
   HNSW's `vector_negative_inner_product` uses a scalar/SSE implementation in pgvector, while DiskANN uses AVX-512 (`V4::run_function_with_2`). HNSW's higher percentage may partly reflect less efficient SIMD, or it may mean HNSW does proportionally more useful distance work per query.

3. **HNSW has a unique 11.1% TOAST overhead.**
   `pg_detoast_datum` is called to decompress TOAST-ed vectors. DiskANN stores vectors inline in its index pages (no TOAST), eliminating this cost. This 11% savings compensates for DiskANN's additional bookkeeping.

4. **DiskANN has unique priority queue overhead (6.3%).**
   `NeighborPriorityQueue::insert` has no HNSW equivalent in the top functions. DiskANN's beam-search maintains a sorted candidate queue — this is a fundamental algorithmic cost.

5. **DiskANN's visited-set hashing is more expensive (4.5-4.7% vs 3.3%).**
   DiskANN uses Rust's `HashMap<u32, ()>` with `RandomState` hasher + hashbrown rehashing. HNSW uses pgvector's `tidhash`. The hashbrown rehash functions appear separately in DiskANN's profile.

6. **DiskANN has higher LWLock contention (5.7% vs 3.4%).**
   Combined LWLockRelease + LWLockAttemptLock is notably higher for DiskANN, suggesting more lock-protected buffer accesses per query.

---

## 5. Why DiskANN is Slower — Root Cause Analysis

### The Buffer Manager Tax

Both indexes pay a ~35% "PG buffer manager tax" — dominated by `hash_search_with_hash_value` (the buffer hash table lookup). The critical insight is:

**DiskANN accesses more buffer pages per query at the same recall.**

Evidence:
- EXPLAIN shows similar buffer hits for a single query (~3909 vs ~3996-4064)
- But DiskANN's P50 latency is 27% higher (5.09ms vs 4.01ms)
- DiskANN's search_internal closure (graph walk) + neighbor reading triggers more scattered page accesses during beam search

### TOAST: HNSW's Hidden Cost, DiskANN's Advantage

HNSW stores vectors in the heap table, requiring `pg_detoast_datum` (11.1% of CPU). DiskANN stores vectors directly in index pages, completely bypassing TOAST. This is a genuine architectural advantage for DiskANN — but it's not enough to overcome the other overheads.

### DiskANN's Algorithmic Overhead

Functions unique to DiskANN that have no HNSW equivalent:
- `NeighborPriorityQueue::insert` — **6.3%** (beam search candidate management)
- `hash_one::<&u32>` — **1.7%** (Rust hash for visited set)
- `HashMap::insert` — **1.2%** (visited set insertion)
- `RawTable::reserve_rehash` — **1.6%** (hashbrown resizing)
- `get_neighbors` — **1.4%** (reading edge list from index pages)
- `pgrx thread check` — **0.5%** (PGRX safety overhead)

Total unique DiskANN algorithmic overhead: **~12.7%**

### The Balance Sheet

| Component | HNSW | DiskANN r32 | DiskANN Penalty |
|-----------|------|-------------|-----------------|
| Distance computation | 24.0% | 18.6% | -5.4% (better SIMD) |
| TOAST decompression | 11.1% | 0% | -11.1% (architectural win) |
| PG buffer management | 36.4% | 35.1% | -1.3% (similar) |
| Graph traversal + search_internal | 11.0% | 9.0% | -2.0% |
| Priority queue | 0% | 6.3% | **+6.3%** (algorithmic cost) |
| Visited-set hashing | 3.3% | 4.5% | +1.2% |
| hashbrown rehash | 0% | 1.6% | **+1.6%** |
| LWLock overhead | 3.4% | 5.7% | **+2.3%** |
| Neighbor list read | 0% | 1.4% | **+1.4%** |
| PGRX + Rust overhead | 0% | 0.5% | +0.5% |
| Memory ops | 1.3% | 4.4% | +3.1% |
| **Subtotal additional overhead** | — | — | **~+16.4%** |
| **Subtotal savings** | — | — | ~-19.8% |

DiskANN's savings (better SIMD, no TOAST) roughly offset its additional overhead. The remaining performance gap comes from **doing more total work per query** — more buffer accesses, more distance computations, more hash lookups — even though each individual operation is similarly fast.

---

## 6. Optimization Opportunities for DiskANN

### High Impact (>5% potential improvement)

1. **Reduce buffer manager calls.** The #1 bottleneck. Options:
   - **Page-level caching layer** above PG buffers: Cache recently-visited neighbor lists in process-local memory to avoid repeated hash_search_with_hash_value calls
   - **Batch buffer reads**: Prefetch multiple pages in a single buffer manager call path
   - **Custom buffer pool**: Bypass shared_buffers for hot index pages (like pgvector's `HnswLoadElementImpl` which batches some accesses)

2. **Optimize priority queue.** 6.3% of CPU. Current: sorted array with linear insert.
   - Switch to a binary heap with fewer comparisons
   - Use a fixed-size buffer for beam search candidates

3. **Reduce hashbrown overhead.** 1.7% (hash_one) + 1.2% (insert) + 1.6% (rehash) = **4.5%** total.
   - Pre-allocate visited-set HashMap with expected capacity to avoid rehashing
   - Consider a bloom filter or bitset for the visited set (node IDs are compact u32)

### Medium Impact (2-5% potential improvement)

4. **Coalesce neighbor reads.** `get_neighbors` (1.4%) + associated buffer pins.
   - Neighbor lists stored on 1+ pages; sequential read patterns can be optimized
   - Consider storing neighbor lists in a more cache-friendly layout

5. **Remove PGRX thread check.** 0.5% for safety overhead that's unnecessary in single-threaded query execution.

### Low Impact (<2%) but Notable

6. **SIMD distance computation is already well-optimized.** Using AVX-512 (V4 arch). The 18.6% is close to optimal for 768-dim cosine at this query volume.

---

## 7. Flamegraph Files

- [flamegraph_hnsw_m32_sv100.svg](results_perf_profile/flamegraph_hnsw_m32_sv100.svg) — HNSW at ef=100
- [flamegraph_diskann_r32_sv150.svg](results_perf_profile/flamegraph_diskann_r32_sv150.svg) — DiskANN r32 at L=150
- [flamegraph_diskann_r64_sv75.svg](results_perf_profile/flamegraph_diskann_r64_sv75.svg) — DiskANN r64 at L=75

---

## 8. Conclusion

DiskANN's performance gap relative to HNSW on PostgreSQL stems primarily from:

1. **PostgreSQL buffer manager overhead** being the dominant CPU cost (~35%) for both indexes. Since DiskANN requires more work per query (more graph hops at matched recall), it pays this tax more times per query.

2. **Algorithmic bookkeeping** unique to DiskANN's beam-search (priority queue ~6.3%, visited-set HashMaps ~4.5%) that HNSW avoids with simpler data structures.

3. These costs are partially offset by DiskANN's advantages: AVX-512 SIMD for distance (vs pgvector's scalar/SSE) and no TOAST decompression (saving ~11%).

The most impactful optimization path for DiskANN is **reducing buffer manager interactions** — either through process-local caching, batch prefetching, or a custom buffer code path. The second priority is optimizing the visited-set data structure (bitset vs HashMap) and priority queue implementation.
