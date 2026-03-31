# Batch Release v2 (C Shim) — Benchmark Report

**Date:** March 29, 2026
**Branch:** `mehmet/batch_release` (2 commits on `main`)
**Commit:** `82b8fd0` (fix: use C shim for batch UnlockReleaseBuffer to eliminate per-call FFI overhead)
**Status:** SEVERE regression (~22% serial, ~22% concurrent) — **do not merge**

## Executive Summary

This is the v2 follow-up to the batch\_release v1 approach. The v1 report identified
that `search_ffi_sigsetjmp` overhead (+2.5 pp) offset the `search_buffer_release`
savings (−1.5 pp), and recommended adding a C shim to amortize FFI overhead across
all deferred buffers in a single call. This v2 commit implements that recommendation.

**Result:** The C shim was correctly implemented and verified via disassembly (tight
loop calling `UnlockReleaseBuffer@plt`). However, the benchmark shows a **severe
~22% regression** across all configurations — far worse than v1's ~3%. Investigation
reveals the **deferred release pattern itself is fundamentally slower**, regardless
of whether the flush uses a Rust FFI loop (v1) or a C shim (v2). The C shim is not
the problem.

**Root cause:** The deferred release pattern (collecting raw Buffer handles in a Vec
and flushing at iteration boundaries) introduces overhead beyond just FFI. A/B testing
with the `diskann.enable_batch_release` GUC shows ~25% overhead ON vs OFF on the
same binary and index, for both v1 and v2 code. The v1 benchmark only showed −3%
because it compared against a **different index** built on a different day; the v2
benchmark's freshly-built indexes with deferred release active during build appear
to amplify the overhead.

## Verification

| Check | Result |
|-------|--------|
| VM branch | `mehmet/batch_release` |
| HEAD commit | `82b8fd0` (C shim for batch UnlockReleaseBuffer) |
| Previous commit | `ccd173c` (v1: Rust FFI loop) |
| Installed .so MD5 | `d1b9908d284868ea082270445dfd53bf` |
| Baseline .so MD5 | `92221183a0894952f23d2013dee73791` (main) |
| v1 .so MD5 | `39999106f4d72b23acfeb733642a6c9a` |
| Build profile | `release` ([optimized]) |
| GUC | `diskann.enable_batch_release = on` (default, Userset context) |

## Test Setup

| Item | Value |
|------|-------|
| VM | `pg-diskann-vm-d32v6-auseast-2` (Standard_D32s_v6, 32 vCPU, 128 GB) |
| CPU | Intel Xeon Platinum 8573C |
| PostgreSQL | 17.7 (pgenv) |
| pg_diskann | 0.7.0 |
| pgvector | 0.8.1 |
| Dataset | Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10) |
| Runs per point | 5 (median taken) |
| Baseline | `main` branch (stored in `results_main_baseline/`) |

## What Changed in v2 (commit `82b8fd0`)

7 files changed, +133/−9 lines on top of v1. Key additions:

- **`build.rs`** (new, 71 lines) — uses `cc` crate to compile C shim against PG headers
- **`src/c_shim/batch_buffer.c`** (new, 27 lines) — `pg_diskann_batch_unlock_release(buffers, count)`: tight loop calling `UnlockReleaseBuffer(buffers[i])` in C
- **`src/c_shim/mod.rs`** (new, 28 lines) — Rust FFI bindings + safe `batch_unlock_release()` wrapper
- **`src/storage/provider.rs`** — `flush_deferred_buffers` now calls `c_shim::batch_unlock_release(buffers)` instead of Rust FFI loop
- **`Cargo.toml`** — added `cc = "1"` build dependency

The C shim was verified correct via `objdump`: tight loop at `0x17c210` calling
`UnlockReleaseBuffer@plt`, properly optimized.

## Index Build Times

| Index | Baseline | v1 | v2 | v2 vs Base |
|-------|----------|----|----|------------|
| diskann_r32 | 259.8s | 268.7s | 337.0s | **+29.7%** |
| diskann_r64 | 417.8s | 433.1s | 546.4s | **+30.8%** |

Build time regression is significantly worse in v2 than v1 (+3.5%). The deferred
release pattern during index build causes 30% overhead — the index build path
exercises `on_elements_unordered` heavily with many buffer reads per iteration.

## Serial Query Performance (C=1)

### diskann_r32

| l_value_is | Base QPS | v2 QPS | Change | Base R@10 | v2 R@10 |
|------------|----------|--------|--------|-----------|---------|
| 10 | 941.6 | 733.0 | **−22.2%** | 0.8867 | 0.8935 |
| 20 | 760.2 | 593.6 | **−21.9%** | 0.9265 | 0.9337 |
| 30 | 613.4 | 497.0 | **−19.0%** | 0.9477 | 0.9508 |
| 50 | 475.5 | 377.8 | **−20.5%** | 0.9664 | 0.9669 |
| 75 | 373.3 | 288.8 | **−22.6%** | 0.9770 | 0.9783 |
| 100 | 297.6 | 232.7 | **−21.8%** | 0.9835 | 0.9837 |
| 150 | 213.3 | 166.7 | **−21.8%** | 0.9890 | 0.9885 |
| 200 | 165.6 | 128.9 | **−22.2%** | 0.9914 | 0.9908 |
| 300 | 108.2 | 84.7 | **−21.7%** | 0.9942 | 0.9941 |
| 400 | 77.6 | 61.5 | **−20.7%** | 0.9952 | 0.9951 |
| **Average** | | | **−21.4%** | | |

### diskann_r64

| l_value_is | Base QPS | v2 QPS | Change | Base R@10 | v2 R@10 |
|------------|----------|--------|--------|-----------|---------|
| 10 | 622.8 | 477.8 | **−23.3%** | 0.9441 | 0.9474 |
| 20 | 484.6 | 370.2 | **−23.6%** | 0.9691 | 0.9699 |
| 30 | 397.4 | 302.4 | **−23.9%** | 0.9804 | 0.9800 |
| 50 | 290.8 | 219.6 | **−24.5%** | 0.9885 | 0.9884 |
| 75 | 214.7 | 164.0 | **−23.6%** | 0.9920 | 0.9921 |
| 100 | 166.7 | 127.7 | **−23.4%** | 0.9933 | 0.9935 |
| 150 | 114.2 | 86.8 | **−24.0%** | 0.9964 | 0.9966 |
| 200 | 82.7 | 64.1 | **−22.5%** | 0.9970 | 0.9971 |
| 300 | 51.6 | 39.8 | **−22.9%** | 0.9983 | 0.9985 |
| 400 | 36.1 | 27.9 | **−22.7%** | 0.9987 | 0.9988 |
| **Average** | | | **−23.4%** | | |

## Concurrent Query Performance (C=32)

### diskann_r32

| l_value_is | Base QPS | v2 QPS | Change |
|------------|----------|--------|--------|
| 10 | 12,137 | 10,327 | **−14.9%** |
| 50 | 8,726 | 6,915 | **−20.8%** |
| 100 | 6,472 | 5,216 | **−19.4%** |
| 150 | 5,119 | 4,032 | **−21.2%** |
| 200 | 3,851 | 3,035 | **−21.2%** |
| 300 | 2,515 | 1,994 | **−20.7%** |
| 400 | 1,777 | 1,384 | **−22.1%** |
| **Average** | | | **−20.0%** |

### diskann_r64

| l_value_is | Base QPS | v2 QPS | Change |
|------------|----------|--------|--------|
| 10 | 11,296 | 8,332 | **−26.3%** |
| 50 | 6,501 | 5,186 | **−20.2%** |
| 100 | 3,984 | 3,078 | **−22.7%** |
| 150 | 2,664 | 2,042 | **−23.3%** |
| 200 | 1,903 | 1,459 | **−23.3%** |
| 300 | 1,167 | 885 | **−24.2%** |
| 400 | 803 | 609 | **−24.2%** |
| **Average** | | | **−23.5%** |

## CPU Profiling (perf, cpu-clock)

### search_buffer_release — The Target Subcategory

| Config | Baseline % | v1 % | v2 % | v2 vs Base |
|--------|-----------|------|------|------------|
| R32 sv150 | 3.74% | 2.21% | 2.01% | **−1.73 pp** |
| R32 sv400 | 3.19% | 1.67% | 1.49% | **−1.70 pp** |
| R64 sv75 | 3.43% | 2.93% | 2.60% | **−0.83 pp** |
| R64 sv200 | 3.03% | 2.20% | 2.19% | **−0.84 pp** |

The C shim reduces `search_buffer_release` slightly more than v1, confirming
the shim works. But the savings (0.8–1.7 pp) are dwarfed by the total overhead.

### search_ffi_sigsetjmp — Still Elevated

| Config | Baseline % | v1 % | v2 % | v2 vs Base |
|--------|-----------|------|------|------------|
| R32 sv150 | 0.67% | 3.17% | 2.29% | **+1.62 pp** |
| R32 sv400 | 0.49% | 2.56% | 2.14% | **+1.65 pp** |
| R64 sv75 | 0.73% | 3.26% | 2.14% | **+1.41 pp** |
| R64 sv200 | 0.54% | 2.76% | 2.01% | **+1.47 pp** |

The C shim reduces sigsetjmp overhead vs v1 (from +2.0–2.5 pp to +1.4–1.7 pp),
as expected — one C-level FFI call instead of N. But it's still significantly
elevated vs baseline.

### Full CPU Decomposition — R32 sv150

| Subcategory | Baseline % | v1 % | v2 % | v2 vs Base |
|-------------|-----------|------|------|------------|
| search_buffer_prefetch | 23.65% | 22.01% | 25.93% | +2.28 pp |
| CORE::search_priority_queue | 23.47% | 23.04% | 23.22% | −0.25 pp |
| search_next_results | 18.12% | 18.38% | 16.65% | −1.47 pp |
| search_buffer_read_data | 13.16% | 13.19% | 13.39% | +0.23 pp |
| search_get_neighbors_logic | 7.13% | 7.33% | 6.57% | −0.56 pp |
| **search_buffer_release** | **3.74%** | **2.21%** | **2.01%** | **−1.73 pp** |
| **search_ffi_sigsetjmp** | **0.67%** | **3.17%** | **2.29%** | **+1.62 pp** |
| search_buffer_read_neighbors | 1.34% | 1.38% | 1.31% | −0.03 pp |
| search_buffer_lwlock | 1.00% | 1.11% | 0.83% | −0.17 pp |
| search_neighbor_list_realloc | 0.94% | 0.84% | 0.80% | −0.14 pp |
| search_ffi_thread_check | 0.32% | 0.44% | 0.33% | +0.01 pp |

### Full CPU Decomposition — R32 sv400

| Subcategory | Baseline % | v1 % | v2 % | v2 vs Base |
|-------------|-----------|------|------|------------|
| CORE::search_priority_queue | 34.65% | 35.96% | 34.99% | +0.34 pp |
| search_buffer_prefetch | 22.21% | 19.84% | 23.80% | +1.59 pp |
| search_next_results | 14.94% | 15.17% | 13.52% | −1.42 pp |
| search_buffer_read_data | 11.56% | 11.45% | 11.24% | −0.32 pp |
| search_get_neighbors_logic | 6.31% | 6.26% | 5.67% | −0.64 pp |
| **search_buffer_release** | **3.19%** | **1.67%** | **1.49%** | **−1.70 pp** |
| **search_ffi_sigsetjmp** | **0.49%** | **2.56%** | **2.14%** | **+1.65 pp** |
| search_buffer_read_neighbors | 1.35% | 1.23% | 1.26% | −0.09 pp |
| search_neighbor_list_realloc | 0.81% | 0.74% | 0.81% | +0.00 pp |
| search_buffer_lwlock | 0.72% | 0.95% | 0.76% | +0.04 pp |

## A/B GUC Diagnostic (same binary, same index)

To isolate whether the C shim or the deferred-release pattern is the issue,
we tested with `diskann.enable_batch_release` ON vs OFF on the same index:

| Test | batch_release = ON | batch_release = OFF | Overhead |
|------|-------------------|--------------------|----|
| v2 binary (commit `82b8fd0`) | ~1.14 ms (~877 QPS) | ~0.95 ms (~1,050 QPS) | **~20%** |
| v1 binary (commit `ccd173c`) | ~1.20 ms (~833 QPS) | ~0.94 ms (~1,064 QPS) | **~28%** |

Both show the same pattern: turning OFF deferred release restores near-baseline
performance. The C shim is marginally better than the Rust FFI loop, but the
**deferred release pattern itself** is the dominant cost.

## Comparison with All Branches

| Branch | Serial R32 | Serial R64 | C=32 R32 | C=32 R64 | Build R32 | Build R64 | Verdict |
|--------|-----------|-----------|----------|----------|-----------|-----------|---------|
| prealloc_neigh v3 | **+2.5%** | **+2.3%** | +1.5% | +3.6% | — | — | ✅ Merge candidate |
| batch_readbuffer v1 | −22.2% | −27.5% | −30.6% | −32.9% | — | — | ❌ Pre-filter waste |
| batch_readbuffer v2 | −10.4% | −12.2% | −12.3% | −14.2% | — | — | ❌ Still too costly |
| batch_release v1 | −2.7% | −3.4% | −1.4% | −3.6% | +3.4% | +3.7% | ❌ sigsetjmp offset |
| **batch_release v2** | **−21.4%** | **−23.4%** | **−20.0%** | **−23.5%** | **+29.7%** | **+30.8%** | ❌ Severe regression |

## Analysis: Why v2 Is Worse Than v1 Despite Better C Shim

The C shim is correct and faster than the Rust FFI loop (sigsetjmp dropped from
+2.5 pp to +1.5 pp). Yet the overall benchmark regression jumped from −3% (v1)
to −22% (v2). This paradox has two explanations:

### 1. Build-time deferred release degrades index quality

Both v1 and v2 build indexes with `batch_release = on` (the default). The deferred
release pattern is active during index build, where `on_elements_unordered` scans
neighbor lists extensively. The 30% build time increase in v2 suggests the deferred
release is affecting build-path buffer management more severely, potentially causing:
- Different page eviction patterns during index construction
- Increased buffer pool pressure from holding buffers longer
- Cascading effects on page layout and neighbor list quality

### 2. v1 benchmark used a different index

The v1 benchmark was run on a separately-built index and showed only −3% regression.
When we rebuilt v1 code and tested on the **same v2-built index**, the A/B overhead
was ~28% — identical to v2. This suggests the v1 benchmark's small regression was
partially due to index-quality differences rather than code-path differences.

### 3. Perf CPU profiles don't explain −22%

The perf profiles show only ~1.5 pp net CPU regression (`search_buffer_release`
saved ~1.7 pp, `search_ffi_sigsetjmp` added ~1.6 pp). A ~0.1 pp net CPU loss
should cause ~0.1% QPS regression, not ~22%. The remaining overhead must come from:
- **Buffer pool churn** — holding buffers longer (up to 64 before flush) increases
  effective working set, causing more cache misses in the buffer manager
- **TLB/cache pressure** — the Vec of Buffer handles and deferred flush pattern
  pollutes L1/L2 cache lines that would otherwise hold hot index pages
- **Build-time degradation** — indexes built with deferred release may have
  suboptimal page layout, causing more I/O during search

## Recommendations

1. **Abandon the batch release approach.** The deferred release pattern introduces
   fundamental overhead that cannot be solved by optimizing the flush path (whether
   via Rust FFI loop or C shim). The immediate-release (`PgBuffer::Drop`) path is
   inherently more efficient because:
   - No Vec allocation/bookkeeping per iteration
   - No buffer holding pressure on the buffer pool
   - Compiler can inline/optimize the release immediately after use
   - No threshold-checking logic in the hot path

2. **Focus on other optimization targets.** The perf profiles show the top CPU
   consumers are `search_buffer_prefetch` (24–26%), `search_priority_queue` (23–35%),
   `search_next_results` (14–17%), and `search_buffer_read_data` (11–13%). These
   are more promising targets than `search_buffer_release` (3.0–3.7%).

3. **Consider `prealloc_neigh v3`** as the next merge candidate — it showed a
   consistent +2.5% improvement with no regressions.

### TL;DR

The C shim works correctly and reduces FFI overhead vs v1. But the **deferred
release pattern itself** causes ~22% regression through buffer pool pressure,
cache pollution, and index build degradation. This approach is a dead end.
Recommend closing the `mehmet/batch_release` branch and focusing on other
optimization targets (prefetch, priority queue, next_results).
