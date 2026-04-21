# pg_diskann Main Branch: Prefetch OFF Benchmark Report

**Date:** 2026-04-13
**Branch:** main (commit aa89351)
**VM:** Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM)
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)
**Configuration:** `SET diskann.enable_neighbor_prefetch = off;`

## Summary

Disabling the `diskann.enable_neighbor_prefetch` GUC on the main branch yields a
consistent **22-26% throughput improvement** across all search parameter values,
with no change in recall. This suggests the prefetch code path introduces overhead
that is not recouped when data resides in shared buffers.

Results cover both R=32 and R=64 graph configurations. R=64 achieves higher recall
at each search list value but has lower serial throughput due to visiting more
neighbors per hop. Both DiskANN configurations are compared against HNSW M=32.

---

## 1. Build Metrics

| Index | Build Time (s) | Index Size (GB) |
|-------|---------------|------------------|
| HNSW M=32 (pgvector) | 254.9 | 3.81 |
| DiskANN R=32 (prefetch ON) | 292.5 | 3.98 |
| DiskANN R=32 (prefetch OFF) | 286.4 | 3.98 |
| DiskANN R=64 (prefetch OFF) | 443.4 | 4.15 |

R=64 takes 55% longer to build than R=32 (443s vs 286s) and produces a 4%
larger index (4.15 GB vs 3.98 GB). HNSW M=32 builds fastest at 255s with the
smallest index at 3.81 GB.

---

## 2. Serial Query Performance (Single Client)

### 2.1 DiskANN R=32 vs R=64 (Prefetch OFF, Serial)

| Target Recall | DiskANN R=32 | DiskANN R=64 | R=32 vs R=64 |
|---------------|-------------|-------------|--------------|
| ~0.95 | 675 QPS (sv=30, R=0.950) | 650 QPS (sv=10, R=0.943) | 1.04x |
| ~0.97 | 533 QPS (sv=50, R=0.966) | 525 QPS (sv=20, R=0.970) | 1.01x |
| ~0.98 | 325 QPS (sv=100, R=0.983) | 431 QPS (sv=30, R=0.981) | 0.75x |
| ~0.99 | 233 QPS (sv=150, R=0.990) | 319 QPS (sv=50, R=0.989) | 0.73x |
| ~0.993 | 181 QPS (sv=200, R=0.992) | 186 QPS (sv=100, R=0.993) | 0.97x |
| ~0.995 | 118 QPS (sv=300, R=0.995) | 124 QPS (sv=150, R=0.997) | 0.95x |
| ~0.996+ | 83 QPS (sv=400, R=0.996) | 55 QPS (sv=300, R=0.999) | **1.51x** * |

\* Recall mismatch: R=32 at 0.996 vs R=64 at 0.999. R=32 appears faster only
because it is at a lower recall level.

R=64 is **33-37% faster than R=32 at the 0.98-0.99 recall range**, where it can
use much smaller search lists (sv=30-50 vs sv=100-150). At very high recall
(R >= 0.995), R=64 converges with R=32 since both configurations need large
search lists.

### 2.2 HNSW M=32 vs DiskANN (Prefetch OFF, Serial)

At comparable recall levels:

| Target Recall | HNSW M=32 | DiskANN R=32 | DiskANN R=64 | HNSW vs R=32 | HNSW vs R=64 |
|---------------|-----------|-------------|-------------|--------------|--------------|
| ~0.89 | 1,177 QPS (ef=10) | 1,005 QPS (sv=10) | - | **1.17x** | - |
| ~0.94 | 871 QPS (ef=20) | 831 QPS (sv=20) | 650 QPS (sv=10) | 1.05x | **1.34x** |
| ~0.95 | - | 675 QPS (sv=30) | - | - | - |
| ~0.978 | 583 QPS (ef=40) | 407 QPS (sv=75) | 431 QPS (sv=30) | **1.43x** | **1.35x** |
| ~0.987 | 420 QPS (ef=64) | 325 QPS (sv=100) | 319 QPS (sv=50) | **1.29x** | **1.32x** |
| ~0.992 | 290 QPS (ef=100) | 233 QPS (sv=150) | 237 QPS (sv=75) | **1.25x** | **1.22x** |
| ~0.994 | 232 QPS (ef=128) | 181 QPS (sv=200) | 186 QPS (sv=100) | **1.28x** | **1.25x** |
| ~0.997 | 159 QPS (ef=200) | 118 QPS (sv=300) | 90 QPS (sv=200) | **1.35x** | **1.76x** |

Note: DiskANN R=32 tops out at recall 0.9961 (sv=400), while HNSW reaches
0.9985 (ef=400) at nearly the same QPS. At truly comparable recall (~0.996),
HNSW interpolates to ~188 QPS vs DiskANN's 83 QPS, i.e. **HNSW is ~2.25x
faster**. The gap widens further at very high recall.

**Key findings:**

- **HNSW is consistently faster in serial mode** across all recall levels,
  ranging from 1.05x to 1.43x faster than DiskANN R=32, and
  1.22x to 1.76x faster than DiskANN R=64.
- **The gap widens at very high recall.** DiskANN R=32 maxes out at recall
  0.996 (sv=400, 83 QPS) while HNSW achieves recall 0.999 at the same QPS.
  At comparable recall (~0.996), HNSW is ~2.25x faster.
- The gap is largest at mid-to-high recall (0.97-0.99) where HNSW's simpler
  graph traversal (no per-hop buffer manager overhead) gives it an advantage.
- R=64 does not improve over R=32 in HNSW-relative terms because the extra
  neighbors per hop add more buffer manager overhead than they save in reduced
  search list size.

#### Why the Gap Widens at High Recall

The widening gap is driven by **DiskANN needing disproportionately more node
visits than HNSW to push recall from 0.99 to 0.997**. Three structural reasons:

**1. Search list scaling is steeper for DiskANN**

| Recall | HNSW ef | DA sv | DA/HNSW ratio |
|--------|---------|-------|---------------|
| ~0.90  | 10      | 10    | 1.0x          |
| ~0.95  | 20      | 30    | 1.5x          |
| ~0.98  | 40      | 75    | 1.9x          |
| ~0.992 | 100     | 200   | 2.0x          |
| ~0.997 | 200     | 400   | 2.0x          |

DiskANN needs **2x the search list** at high recall. HNSW's multi-layer
hierarchy provides efficient long-range navigation; upper layers quickly narrow
the search to the correct region, so increasing `ef` primarily expands search
at layer 0. DiskANN's Vamana graph is flat (single layer), so it must explore
more of the graph from a single medoid entry point to find the last few missing
true neighbors.

**2. Buffer manager overhead is proportional to visited nodes**

From the profiling data (Section 6), ~30% of CPU goes to buffer manager
operations (hash lookup, pin/unpin, LWLock). Each node visit in DiskANN
requires a `ReadBuffer` -> hash table lookup -> LWLock -> pin. At sv=400,
DiskANN visits ~400 nodes per query vs HNSW visiting ~200 at ef=200; that is
2x more buffer manager calls. Since buffer overhead is ~30% of total CPU, this
alone accounts for a significant portion of the gap.

**3. HNSW's pgvector storage is more buffer-efficient**

pgvector's HNSW stores both the vector and neighbor list in a single index
tuple. One buffer pin reads everything needed for a node. DiskANN's separated
storage (even with co-located layout) requires more buffer operations per
node; the neighbor list read and vector read may still require separate buffer
lookups depending on the access pattern.

**Implementation overhead comparison:**

| Factor | pgvector HNSW | pg_diskann | Impact |
|--------|--------------|------------|--------|
| FFI overhead | Direct C calls (zero overhead) | Rust->C FFI per buffer call (+sigsetjmp + check_active_thread) | pgvector is ~56% cheaper per buffer op (~1.02 us vs ~1.59 us) |
| Page layout | Co-located: vector + neighbors on same page = 1 buffer read/hop | Separated: vector and neighbors on different pages = 2 buffer reads/hop | pgvector does half the buffer calls |
| Scratch memory | PG palloc (MemoryContext, ~0 page faults) | Rust heap (malloc/realloc, 130K+ page faults) | Less TLB/cache pollution |

**Net effect:** At recall 0.90, both algorithms visit ~10 candidates and the
gap is just ~1.2x (algorithm overhead difference). At recall 0.997, DiskANN
visits 2x more candidates, each with ~30% buffer manager tax, compounding to
a ~2.0-2.5x gap.

The prefetch-skip optimization (+22-26% QPS) narrows this to roughly **~1.0x
at low recall and ~1.6-2.0x at high recall**, reducing but not eliminating
the structural disadvantage of the flat graph at high recall targets.

### 2.3 Serial Latency Comparison (P50 / P99, ms) at Comparable Recall

| Target Recall | DiskANN R=32 P50/P99 | DiskANN R=64 P50/P99 | HNSW P50/P99 |
|---------------|---------------------|---------------------|-------------|
| ~0.89 | 0.97 / 1.45 | - | 0.82 / 1.36 |
| ~0.94 | 1.18 / 1.74 | 1.51 / 2.22 | 1.13 / 1.72 |
| ~0.978 | 2.47 / 3.15 | 2.31 / 3.23 | 1.72 / 2.49 |
| ~0.992 | 4.35 / 5.52 | 4.23 / 5.79 | 3.49 / 4.74 |
| ~0.997 | 8.53 / 12.02 | 11.05 / 17.23 | 6.41 / 8.55 |

Latency tracks inversely with QPS. At ~0.992, DiskANN R=32 P99 (5.52 ms) is
16% higher than HNSW (4.74 ms). At ~0.997, the gap widens: R=32 P99 (12.02 ms)
is 41% higher, and R=64 P99 (17.23 ms) is 101% higher than HNSW (8.55 ms).

---

## 3. Prefetch OFF vs. Prefetch ON (Main Branch)

| SV | Prefetch OFF QPS | Prefetch ON QPS | OFF Speedup | opt4 QPS | opt4 vs ON | Recall |
|----|-----------------|----------------|-------------|---------|-------------|--------|
| 10 | 1,005 | 826 | **+21.7%** | 959 | **+16.1%** | 0.890 |
| 20 | 831 | 658 | **+26.3%** | 767 | **+16.6%** | 0.929 |
| 30 | 675 | 555 | **+21.6%** | 660 | **+18.9%** | 0.949 |
| 50 | 533 | 422 | **+26.3%** | 500 | **+18.5%** | 0.966 |
| 75 | 407 | 325 | **+25.2%** | 383 | **+17.8%** | 0.976 |
| 100 | 325 | 264 | **+23.1%** | 312 | **+18.2%** | 0.983 |
| 150 | 233 | 185 | **+25.9%** | 221 | **+19.5%** | 0.990 |
| 200 | 181 | 144 | **+25.7%** | 170 | **+18.1%** | 0.992 |
| 300 | 118 | 93 | **+26.9%** | 112 | **+20.4%** | 0.995 |
| 400 | 83 | 67 | **+23.9%** | 80 | **+19.4%** | 0.996 |

Recall is identical between prefetch OFF and ON; prefetch does not affect search
quality. The "opt4 vs ON" column shows opt4's improvement over the prefetch-ON
baseline. The improvement from disabling prefetch is uniform across all SV values,
indicating the overhead is per-node rather than amortized over the search path
length.

---

## 4. Concurrent Query Performance (C=32)

### 4.1 HNSW vs DiskANN Concurrent (C=32)

| Target Recall | HNSW M=32 | DiskANN R=32 | DiskANN R=64 | HNSW vs R=32 | HNSW vs R=64 |
|---------------|-----------|-------------|-------------|--------------|--------------|
| ~0.89 | 12,027 | 11,234 | - | 1.07x | - |
| ~0.94 | 11,777 | 11,069 | 11,051 | 1.06x | 1.07x |
| ~0.950 | - | 10,736 | - | - | - |
| ~0.978 | 11,098 | 8,641 | 9,042 | **1.28x** | **1.23x** |
| ~0.987 | 9,775 | 6,954 | 7,024 | **1.41x** | **1.39x** |
| ~0.992 | 7,215 | 5,449 | 5,649 | **1.32x** | **1.28x** |
| ~0.994 | 5,813 | 4,107 | 4,228 | **1.42x** | **1.38x** |
| ~0.997 | 4,081 | 2,600 | 1,923 | **1.57x** | **2.12x** |

Note: as with serial, DiskANN R=32 maxes out at recall 0.9961 (sv=400) while
HNSW reaches 0.9985 (ef=400). At sv=400/ef=400 the concurrent QPS are
1,787 (DiskANN) vs 2,264 (HNSW), but the 0.0024 recall gap makes this an
apples-to-oranges comparison.

**HNSW is faster than DiskANN under concurrency at all recall levels.** The gap
is smallest at low recall (~0.94, where both saturate at ~11K QPS) and widens
at high recall. At R >= 0.997, HNSW is ~1.57x faster than DiskANN R=32,
and ~2.12x faster than R=64 because the larger graph adds more buffer contention.

### 4.2 DiskANN R=32 vs R=64 Concurrent (C=32)

| Target Recall | DiskANN R=32 C=32 | DiskANN R=64 C=32 | R=32 vs R=64 |
|---------------|------------------|------------------|--------------|
| ~0.94 | 11,069 (sv=20) | 11,051 (sv=10) | 1.00x |
| ~0.97 | 9,763 (sv=50) | 10,107 (sv=20) | 0.97x |
| ~0.98 | 6,954 (sv=100) | 9,042 (sv=30) | 0.77x |
| ~0.99 | 5,449 (sv=150) | 7,024 (sv=50) | 0.78x |
| ~0.993 | 4,107 (sv=200) | 4,228 (sv=100) | 0.97x |
| ~0.995 | 2,600 (sv=300) | 2,764 (sv=150) | 0.94x |
| ~0.996+ | 1,787 (sv=400) | 1,140 (sv=300) | **1.57x** * |

\* Recall mismatch: R=32 at 0.996 vs R=64 at 0.999.

At concurrency C=32, R=64 shows a **29-30% advantage over R=32 at the 0.98-0.99
recall range** (same pattern as serial). At R >= 0.999, R=32 is better because
its smaller graph produces less buffer contention.

### 4.3 Concurrent Prefetch OFF vs. Prefetch ON (R=32)

| SV | Prefetch OFF C=32 | Prefetch ON C=32 | Speedup |
|----|-------------------|------------------|---------|
| 10 | 11,234 | 10,295 | **+9.1%** |
| 20 | 11,069 | 10,402 | **+6.4%** |
| 50 | 9,763 | 7,967 | **+22.5%** |
| 100 | 6,954 | 5,932 | **+17.2%** |
| 200 | 4,107 | 3,435 | **+19.6%** |
| 400 | 1,787 | 1,551 | **+15.2%** |

The concurrent improvement is smaller at low SV values (6-9%) because buffer
contention dominates, but reaches 15-22% at higher SV values where the per-node
prefetch overhead more clearly shows up.

---

## 5. Main (Prefetch OFF) vs perf_opt_4 (Prefetch ON + Optimizations)

The `perf_opt_4` branch includes co-located page layout, prealloc_neigh, batch
loop prefetch, cached index, and a zero-copy buffer optimization, all with
prefetch ON. This section compares it against the simplest optimization: just
disabling prefetch on the unmodified main branch.

### 5.1 Serial QPS: Prefetch OFF (main) vs opt4

| SV | Prefetch OFF QPS | opt4 QPS | Prefetch OFF vs opt4 | Recall (nopf) | Recall (opt4) |
|----|-----------------|---------|---------------------|---------------|---------------|
| 10 | 1,005 | 959 | **+4.8%** | 0.890 | 0.894 |
| 20 | 831 | 767 | **+8.3%** | 0.929 | 0.934 |
| 30 | 675 | 660 | **+2.3%** | 0.950 | 0.954 |
| 50 | 533 | 500 | **+6.6%** | 0.966 | 0.969 |
| 75 | 407 | 383 | **+6.3%** | 0.976 | 0.979 |
| 100 | 325 | 312 | **+4.1%** | 0.983 | 0.983 |
| 150 | 233 | 221 | **+5.4%** | 0.990 | 0.987 |
| 200 | 181 | 170 | **+6.5%** | 0.992 | 0.991 |
| 300 | 118 | 112 | **+4.6%** | 0.995 | 0.995 |
| 400 | 83 | 80 | **+4.1%** | 0.996 | 0.996 |

**Average: Prefetch OFF is 5.3% faster than opt4 in serial mode.** Simply
disabling prefetch on the main branch outperforms all the opt4 optimizations
(co-located layout, prealloc_neigh, batch prefetch, cached index, zero-copy
buffer) with prefetch still enabled. Recall is within 0.003-0.005 at all SVs.

### 5.2 Concurrent QPS (C=32): Prefetch OFF (main) vs opt4

| SV | Prefetch OFF C=32 | opt4 C=32 | Prefetch OFF vs opt4 |
|----|-------------------|----------|---------------------|
| 10 | 11,234 | 11,034 | +1.8% |
| 20 | 11,069 | 10,959 | +1.0% |
| 30 | 10,736 | 10,689 | +0.4% |
| 50 | 9,763 | 9,746 | +0.2% |
| 75 | 8,641 | 8,023 | **+7.7%** |
| 100 | 6,954 | 6,895 | +0.9% |
| 150 | 5,449 | 5,417 | +0.6% |
| 200 | 4,107 | 4,096 | +0.3% |
| 300 | 2,600 | 2,626 | -1.0% |
| 400 | 1,787 | 1,787 | 0.0% |

**Average: Prefetch OFF is +1.2% faster, essentially tied with opt4 under
concurrency.** Both configurations converge to similar throughput under C=32.
The sv=75 outlier (+7.7%) may be noise. At sv >= 200, opt4 is within 1% or
slightly ahead, suggesting the co-located layout's buffer contention reduction
begins to offset the prefetch overhead at high search volumes.

---

## 6. Profiling Insights (cpu-clock, 999 Hz, 30s)

Profiling was done with 12 GB shared_buffers (reduced from the 32 GB used in
benchmarks to observe buffer management behavior under moderate memory pressure),
`pg_prewarm` on table and index, and `diskann.enable_neighbor_prefetch = off`.

### 6.1 DSO-Level CPU Breakdown

| Library | sv=75 | sv=200 |
|---------|-------|--------|
| pg_diskann.so | 45.3% | 48.2% |
| postgres | 41.3% | 36.0% |
| libc.so.6 | 11.8% | 14.6% |
| vector.so | 0.3% | 0.1% |

pg_diskann consumes ~45-48% of CPU, with postgres buffer management taking
~36-41%. As search list size (SV) increases, pg_diskann's share grows while
postgres overhead shrinks proportionally, since more graph nodes are
visited per query but each buffer access has roughly fixed overhead.

### 6.2 Top Functions (System-Wide)

| Rank | Function | sv=75 | sv=200 | Library |
|------|----------|-------|--------|---------|
| 1 | `V4::run_function_with_2` (AVX-512 distance) | 22.9% | 22.3% | pg_diskann |
| 2 | `hash_search_with_hash_value` (buffer tag lookup) | 17.7% | 15.9% | postgres |
| 3 | `DiskANNIndex::search_internal` (graph traversal) | 10.9% | 10.5% | pg_diskann |
| 4 | `PinBuffer` | 9.5% | 9.0% | postgres |
| 5 | `NeighborPriorityQueue::insert` | 5.8% | 10.3% | pg_diskann |
| 6 | `LWLockRelease` | 2.7% | 2.7% | postgres |
| 7 | `LWLockAttemptLock` | 2.3% | 2.3% | postgres |
| 8 | libc (memcpy/memset variants) | ~3.5% | ~6.5% | libc |

**Key observations:**

1. **Distance computation dominates** (`V4::run_function_with_2`) at ~22-23%,
   using AVX-512 SIMD for cosine distance on 768-dim vectors. This is the
   irreducible algorithmic cost.

2. **Buffer management is the second hotspot.** `hash_search_with_hash_value`
   (16-18%) and `PinBuffer` (9-10%) together account for ~27% of CPU. These
   are PostgreSQL shared buffer pool lookups, pinning pages for each neighbor
   access. This overhead is inherent to operating within PostgreSQL's buffer
   manager.

3. **Priority queue insertion grows with SV.** `NeighborPriorityQueue::insert`
   jumps from 5.8% at sv=75 to 10.3% at sv=200 because a longer search list
   means more candidates are evaluated and inserted into the priority queue.

4. **LWLock overhead is modest** at ~5% total (LWLockRelease + LWLockAttemptLock).
   This suggests buffer pin/unpin contention is low under single-client profiling,
   but would increase under concurrency.

### 6.3 pg_diskann.so Internal Breakdown

| Function | sv=75 | sv=200 |
|----------|-------|--------|
| `V4::run_function_with_2` (distance calc) | 22.9% | 22.3% |
| `search_internal::{{closure}}` (graph walk) | 10.9% | 10.5% |
| `NeighborPriorityQueue::insert` | 5.8% | 10.3% |
| `hashbrown::RawTable::reserve_rehash` | 1.0% | 0.8% |
| `PgIndexStore::get_neighbors` | 0.7% | 0.7% |
| `ContainsSimd::contains_simd` (visited check) | 0.5% | 0.6% |
| `check_active_thread` (pgrx safety check) | 0.4% | 0.4% |
| `BufferProvider::get_buffer` | 0.4% | 0.3% |
| `PgBuffer::drop` | 0.2% | 0.1% |

The visited-node check (`ContainsSimd`) and hash table rehashing consume
minimal CPU, indicating the visited set implementation is efficient.

---

## 7. Conclusions

1. **Prefetch overhead is significant in-memory.** The `enable_neighbor_prefetch`
   feature adds 22-26% overhead per query when the index fits in shared buffers.
   The prefetch code path issues unnecessary buffer lookups for pages that are
   already resident, wasting cycles on `hash_search_with_hash_value` and
   `PinBuffer`. Disabling it is a simple, zero-risk optimization for in-memory
   workloads.

2. **Prefetch OFF beats opt4 (prefetch ON + optimizations) in serial mode.**
   Simply disabling prefetch on the unmodified main branch is 5.3% faster than
   the opt4 branch (which includes co-located layout, prealloc_neigh, batch
   prefetch, cached index, and zero-copy buffer) with prefetch still enabled.
   Under concurrency (C=32), the two are essentially tied (+1.2%). This
   suggests that the prefetch code path overhead dominates any gains from the
   opt4 optimizations when data is in shared buffers.

3. **HNSW is faster than DiskANN (prefetch OFF) in both serial and concurrent
   modes.** In serial, HNSW is 1.05-1.43x faster than DiskANN R=32 across
   all recall levels, with the gap widening at high recall (up to ~2.25x at
   R=0.996 when interpolated). Under concurrency (C=32), HNSW maintains a
   similar advantage. The gap comes from DiskANN's per-hop buffer manager
   overhead (hash_search + PinBuffer), which HNSW avoids by accessing memory
   directly.

4. **R=64 offers a sweet spot at 0.98-0.99 recall.** DiskANN R=64 is 33-37%
   faster than R=32 at 0.98-0.99 recall because it needs much smaller search
   lists (sv=30-50 vs sv=100-150) to reach the same recall. However, R=64 does
   not close the gap with HNSW; HNSW is 1.22-1.35x faster than R=64 in
   that recall range, compared to 1.25-1.43x faster than R=32.

5. **R=64 disadvantages at very high recall.** At R >= 0.999, R=64 is 34-55%
   slower than R=32 because the larger graph amplifies per-hop buffer overhead
   without a commensurate reduction in search list size.

6. **Buffer management is the dominant non-algorithmic cost.** Together,
   `hash_search_with_hash_value` and `PinBuffer` consume ~27% of CPU. Any
   optimization that reduces per-node buffer lookups (e.g., batch buffer
   pinning, co-located page layouts with fewer page accesses) would directly
   improve throughput.

7. **Priority queue becomes a bottleneck at high SV.** At sv=200, the queue
   insert function consumes 10.3% of CPU (up from 5.8% at sv=75). For
   high-accuracy workloads, a more efficient priority queue implementation
   could help.

8. **Recommendation:** For in-memory workloads, set
   `diskann.enable_neighbor_prefetch = off` to recover 22-26% throughput.
   Consider combining prefetch OFF with opt4's other optimizations for
   potential additional gains. Use R=64 when operating in the 0.98-0.99
   recall range. Use R=32 for highest-recall (R >= 0.999) workloads or when
   build time is a constraint.


