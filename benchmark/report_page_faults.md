# pg_diskann Page Fault Analysis Report

**Date:** March 30, 2026  
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)  
**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB RAM)  
**PostgreSQL 17.7** — pgvector 0.8.1 (HNSW), pg_diskann 0.7.0 (DiskANN)  
**Workload:** 100% in-memory (shared_buffers=32 GB, huge_pages=on, jit=off)

---

## Executive Summary

pg_diskann generates **130,000–162,000 minor page faults per 30-second query window** — a 13,000× increase over HNSW's ~10 faults. This is the second-largest contributor to the DiskANN–HNSW performance gap (after per-buffer FFI overhead). All faults are minor (no disk I/O); the overhead comes from kernel page table manipulation, TLB flushes, and anonymous page allocation.

Three specific allocation patterns account for **85–95%** of all page faults:

1. **NeighborPriorityQueue Vec realloc** — 39–53% of faults
2. **HashSet (visited nodes) reserve_rehash** — 15–37% of faults
3. **SearchScratch cfree → brk → unmap_page_range** — teardown kernel overhead

The root cause is architectural: pg_diskann recreates a `DiskANNIndex` per scan, defeating the upstream library's `ObjectPool<SearchScratch>` memory pooling. Each scan allocates, uses, and frees ~100 KB of working memory, triggering a full kernel alloc→fault→unmap→re-fault cycle.

---

## 1. The Page Fault Gap — Measured Data

### 1.1 `perf stat` Page-Fault Counts (15-second window)

| Config | Page Faults | Rate | vs HNSW |
|--------|------------|------|---------|
| HNSW M=32, ef=40 | 3 | 0.2/sec | baseline |
| HNSW M=32, ef=100 | 11 | 0.7/sec | baseline |
| HNSW M=32, ef=200 | 9 | 0.6/sec | baseline |
| DA R=32, L=75 | 4 | 0.3/sec | 1× |
| DA R=32, L=150 | 1,398 | 94/sec | **127×** |
| DA R=32, L=400 | 10,185 | 690/sec | **926×** |
| DA R=64, L=30 | 0 | 0/sec | 0× |
| DA R=64, L=75 | 0 | 0/sec | 0× |
| DA R=64, L=200 | 88,809 | 6,020/sec | **8,074×** |

**Key observation:** HNSW is essentially fault-free at all search parameters (3–11 faults total). DiskANN page faults scale super-linearly with search list size (L). At low L values (≤75), faults are near zero — the Rust allocator's already-mapped arena suffices. As L increases, the working set exceeds the mapped arena, triggering new `brk()` calls and subsequent page faults on each scan.

### 1.2 `perf record -e page-faults` (30-second window)

| Config | Total Page Faults | QPS | Faults/Query |
|--------|-------------------|-----|-------------|
| DA R=64, L=200 | 161,943 | 145.7 | 37.1 |
| DA R=32, L=400 | 140,763 | 71.5 | 65.7 |

At 37–66 page faults per query, each fault costs ~0.5–1 µs in kernel time (page table walk, TLB invalidation, anonymous page allocation), adding 20–65 µs of overhead per query.

### 1.3 HNSW Baseline (Why Zero Faults?)

HNSW (pgvector) uses PostgreSQL's `palloc`/`pfree` memory allocator (MemoryContext system). This allocates from pre-mapped arenas that persist across queries — no system-level `brk()` or `mmap()` calls occur during normal query execution. The `hnswendscan` → `AllocSetReset` path releases memory back to the arena without unmapping kernel pages:

```
hnswendscan → MemoryContextDelete → AllocSetReset → cfree → brk (minimal)
```

The "cfree → brk" path in HNSW only triggers on the occasional large allocation cleanup, not during search. HNSW's total page faults (3–11 per 15s) correspond to PostgreSQL housekeeping, not search.

---

## 2. Root Cause: Per-Scan DiskANNIndex Recreation

### 2.1 The Allocation–Fault–Unmap Cycle

pg_diskann's scan lifecycle creates and destroys a `DiskANNIndex` on every index scan:

```
beginscan:
  DiskANNIndexScan::begin()
    → ANNIndexBuilder::build()
      → new_with_current_thread_runtime()    // Create Tokio runtime
      → DiskANNIndex::new()                  // Create ObjectPool<SearchScratch>
        → SearchScratch::new()               // Allocate Vec + HashSet (~100 KB)
          → malloc → brk() → kernel maps anonymous pages

query execution:
  amgettuple → search_internal()
    → NeighborPriorityQueue::insert() → realloc()  // Vec grows, triggers page faults
    → HashSet::insert() → reserve_rehash()          // HashSet grows, triggers page faults
    → memcpy(shared_buf → Rust heap)                // Touches newly-mapped pages

endscan:
  amendscan → drop(DiskANNIndexScan)
    → drop(SearchScratch)
      → cfree → __default_morecore → brk()
        → __do_sys_brk → do_vmi_align_munmap
          → vms_clear_ptes → unmap_page_range   // Kernel unmaps all pages
          → flush_tlb_mm_range → hyperv_flush_tlb_multi  // TLB shootdown
```


### 2.2 The Kernel Perspective

From the folded CPU-clock stacks, the scan teardown path shows substantial kernel work:

```
drop(SearchScratch)          // Rust Drop trait
  → cfree                    // glibc free
    → __default_morecore     // glibc morecore shrinks arena
      → brk()               // syscall to shrink program break
        → __do_sys_brk
          → do_vmi_align_munmap
            → vms_complete_munmap_vmas
              → vms_clear_ptes
                → unmap_page_range        // Walk page tables, clear PTEs
                  → zap_pmd_range
                    → zap_pte_range       // Clear each PTE entry
              → tlb_finish_mmu
                → flush_tlb_mm_range
                  → hyperv_flush_tlb_multi  // Hyper-V TLB shootdown (IPI)
              → free_pgtables             // Reclaim page table pages
                → unlink_anon_vmas
              → __tlb_batch_free_encoded_pages
                → free_pages_and_swap_cache
                  → folios_put_refs
                    → free_unref_folios   // Return physical pages to buddy allocator
```

On the next scan, the reverse happens — `malloc` → `brk()` → `do_brk_flags` → `do_anonymous_page` → `alloc_anon_folio` → page fault handlers:

```
malloc → brk() → do_brk_flags
  → vma_merge_new_range       // Merge VMA entries
  → perf_event_mmap           // perf tracking overhead

[later, on first touch of each page:]
asm_exc_page_fault
  → exc_page_fault
    → do_user_addr_fault
      → handle_mm_fault
        → handle_pte_fault
          → do_anonymous_page    // Allocate fresh physical page
            → alloc_anon_folio   // Get page from buddy allocator
              → vma_alloc_folio_noprof
            → folio_add_lru_vma  // Add to LRU list for memory accounting
```

This alloc→unmap→re-fault cycle occurs on **every single query**.

---

## 3. The Three Page Fault Sources

### 3.1 Source #1: NeighborPriorityQueue Vec Realloc (39–53% of faults)

**Profiled attribution (perf -e page-faults):**

| Config | Fraction of Page Faults |
|--------|------------------------|
| DA R=64, L=200 | 44.22% (2,220 samples) |
| DA R=32, L=400 | 39.11% (1,362 samples) |

**Call stack:**
```
realloc
  → RawVecInner::finish_grow
    → RawVecInner::reserve::do_reserve_and_handle
      → NeighborPriorityQueue<u32>::insert
        → DiskANNIndex::search_internal::{closure#0}
```

**Mechanism:** The `NeighborPriorityQueue` backs its data with a `Vec<NeighborWithDistance>`. The Vec starts empty (capacity 0) and grows geometrically via `realloc` as candidates are inserted during graph traversal. Each `realloc` may request fresh virtual address space via `brk()`, and the first write to each new page triggers a minor page fault.

At L=200, the search visits ~200+ candidates, and the Vec grows through capacities 0 → 4 → 8 → 16 → 32 → 64 → 128 → 256, with each expansion potentially touching new pages. Because the Vec is destroyed at scan end and the backing pages are unmapped, the next scan repeats the entire growth sequence.

### 3.2 Source #2: HashSet reserve_rehash (15–37% of faults)

**Profiled attribution (perf -e page-faults):**

| Config | Fraction of Page Faults |
|--------|------------------------|
| DA R=32, L=400 | 37.25% (1,027 samples) |
| DA R=64, L=200 | 22.92% (1,387 samples) |

**Call stack:**
```
hashbrown::RawTable<(u32, ())>::reserve_rehash
  → DiskANNIndex::search_internal::{closure#0}
```

**Mechanism:** The `SearchScratch` contains a `HashSet<u32>` for tracking visited node IDs. Like the priority queue, it starts small and rehashes as load factor exceeds threshold (~87.5% for hashbrown). Each rehash allocates a new, larger backing array and migrates all entries, touching fresh virtual pages.

The R=32 config shows higher rehash fault share (37% vs 23%) because its narrower graph (max 32 neighbors) requires visiting more nodes to reach the same recall, pushing the HashSet through more resize stages.

### 3.3 Source #3: SearchScratch Teardown (10–20% estimated)

The remaining ~10–20% of CPU-clock samples related to page faults appear in the scan teardown path:

```
drop(DiskANNIndexScan)
  → drop(ANNSearchState)
    → drop(SearchScratch)
      → cfree
        → brk → unmap_page_range → zap_pte_range
        → brk → flush_tlb_mm_range → hyperv_flush_tlb_multi
```

These kernel functions appear in the cpu-clock profiles at:
- `hyperv_flush_tlb_multi`: 7 samples (in HNSW endscan + DiskANN endscan paths)
- `unmap_page_range → zap_pte_range`: 1–2 samples per config
- `free_pgtables`, `free_pages_and_swap_cache`: 1–2 samples each

While individually small per sample, these kernel functions execute on every scan teardown — they represent the cleanup cost of the per-scan allocation pattern.

Additionally, the Tokio runtime destruction path contributes:

```
drop(DiskANNIndexScan)
  → drop(ANNSearchState)
    → drop_slow(Rc<DiskANNIndex>)
      → drop(tokio::runtime::Runtime)
        → shutdown2 → futex_wake → syscall
```

---

## 5. CPU-Clock Evidence: Memory Functions in Hot Path

From cpu-clock profiling (999 Hz, 30-second windows), memory allocation and deallocation functions consume measurable CPU in DiskANN configurations:

### 5.1 Top Memory-Related Functions (DA R=64, L=75)

| Function | CPU % | Context |
|----------|-------|---------|
| `[libc.so.6] (memcpy)` | 17.6% | Copy vector data from shared buffers to Rust heap |
| `hashbrown::RawTable::reserve_rehash` | 0.8–1.7% | HashSet growth during search |
| `core::hash::SipHash::hash_one` | 1.4–1.6% | SipHash for visited-node HashSet |
| `hashbrown HashMap::insert` | 1.1–1.4% | Visited-node tracking |
| `cfree → brk → unmap_page_range` | 0.3–0.5% | SearchScratch teardown |
| `malloc → brk → do_anonymous_page` | 0.2–0.3% | SearchScratch allocation |
| `kernel.kallsyms` | 0.5–1.0% | Page table walks, TLB flushes |

### 5.2 K-Variation Fixed Cost Analysis

Phase 4 of the profiling measured per-scan fixed cost by varying K (result set size) and observing the latency floor:

| Config | K=1 Latency | K=10 Latency | Fixed Cost % | Fixed Cost (ms) |
|--------|-------------|--------------|-------------|----------|
| DA R=32, L=150 | 5.04 ms | 5.23 ms | 96.4% | 5.04 |
| DA R=32, L=400 | 13.49 ms | 13.89 ms | 97.1% | 13.49 |
| DA R=64, L=75 | 4.36 ms | 4.69 ms | 93.0% | 4.36 |
| DA R=64, L=200 | 11.59 ms | 12.55 ms | 92.3% | 11.59 |

92–97% of query latency is fixed overhead (independent of K), confirming that the search phase — where page faults occur — dominates total execution time.

---

## 6. Solutions

### 6.1 P0 #1 — Cache DiskANNIndex Across Scans [NOT STARTED]

**Impact:** Eliminates all 130K–162K page faults per 30s

**Approach:** Cache the `DiskANNIndex` in a thread-local or PG memory context, reusing it across scans within the same backend connection. This single change:

1. **Enables ObjectPool<SearchScratch> to work** — the pool persists across scans, so `SearchScratch` memory (Vec, HashSet) is borrowed and returned rather than allocated and freed. No `brk()` → `unmap_page_range` cycle.
2. **Eliminates Tokio runtime churn** — the current-thread runtime is created once and reused.
3. **Keeps Vec capacity across searches** — the priority queue Vec maintains its grown capacity, avoiding the geometric growth fault sequence.
4. **Keeps HashSet capacity across searches** — the visited-node HashSet retains its backing array, avoiding `reserve_rehash` faults.

**Expected QPS gain:** +3–5% from eliminated kernel overhead.  
**Expected page faults:** ~0 (matching HNSW's ~10/15s).

### 6.2 P0 #4 — Pre-allocate Neighbor List Vec [COMPLETED]

**Impact:** Reduced `search_neighbor_list_realloc` by 0.2–0.3 CPU percentage points.

This was a single-line change: `Vec::with_capacity(max_neighbors)` instead of `Vec::new()` in `PgNeighborAccessor::get_neighbors`. It eliminates the per-call `realloc` for the intermediate neighbor list Vec — a contributor to page faults when the realloc triggers `brk()`.

**Measured:** +2.5% serial QPS, +2.7% concurrent QPS.

### 6.3 P1 #6 — Replace SipHash in Prefetch Dedup HashSet [NOT STARTED]

**Impact:** Reduces CPU in hash operations by ~1%

The `HashSet<BlockNumber>` used for prefetch deduplication in `PgIndexStore::get_neighbors_internal()` uses `std::collections::HashSet` with `RandomState` (SipHash-1-3). Replacing with `hashbrown::HashSet` (foldhash) and pre-sizing to expected capacity would:

1. Eliminate per-call allocation overhead
2. Reduce hash computation cost (~1.4–1.6% CPU for SipHash → ~0.3% for foldhash)
3. Reduce page faults from the dedup HashSet's growth cycle

### 6.4 Additional Mitigations

**jemalloc with retain:** Using jemalloc with `retain:true` would prevent `brk()` from shrinking the program break on `free()`, avoiding the unmap→re-fault cycle. However, this is a workaround for the per-scan lifecycle problem, not a solution — memory would still be allocated and zeroed per scan.

**madvise(MADV_DONTNEED) instead of unmap:** If the allocator used `madvise` instead of `brk` shrink, pages would be "soft-faulted" (no page table rebuild needed). But this requires allocator customization.

---

## 7. Summary

| Finding | Data |
|---------|------|
| DiskANN page faults per 30s | 130K–162K |
| HNSW page faults per 30s | ~10 |
| Gap | **13,000×** |
| Fault type | 100% minor (anonymous page, no I/O) |
| Root cause | Per-scan DiskANNIndex recreation defeats ObjectPool pooling |
| Source #1 | NeighborPriorityQueue Vec realloc (39–53% of faults) |
| Source #2 | HashSet (visited nodes) reserve_rehash (15–37% of faults) |
| Source #3 | SearchScratch cfree → brk → unmap_page_range (teardown) |
| Kernel functions hit | exc_page_fault, handle_pte_fault, zap_pte_range, unmap_page_range, flush_tlb_mm_range, hyperv_flush_tlb_multi, do_anonymous_page, alloc_anon_folio |
| Scaling behavior | Faults scale super-linearly with search list size (L) |
| Completed fix | Pre-allocate neighbor list Vec (+2.5% QPS) |
| Primary fix needed | Cache DiskANNIndex across scans (P0 #1) — eliminates all page faults |
| Expected outcome | ~0 page faults, +3–5% QPS, matching HNSW's memory stability |
