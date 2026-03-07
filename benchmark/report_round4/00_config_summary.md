# Round 4 — Concurrency Benchmark Report

**Date:** 2025-03-03  
**VM:** Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, 2 TB NVMe)  
**Dataset:** Cohere Medium 1M (768-dim, cosine)  
**PostgreSQL:** 17.7 + pgvector 0.8.1 + pg_diskann 0.6.3  

---

## What's New in Round 4

Round 4 adds **concurrent query testing** at 4 concurrency levels (1, 10, 50, 100 threads).
Each concurrent level runs for 30 seconds per search parameter, measuring aggregate throughput (QPS),
recall, and latency percentiles under realistic multi-client workloads.

---

## Build Summary

| Index | Type | Build Params | Build Time | Index Size |
|-------|------|-------------|------------|------------|
| hnsw_m32 | HNSW | m=32, ef_construction=256 | 266.4s | 3.8 GB |
| diskann_r32 | DiskANN | R=32, l_ib=200 | 293.6s | 4.0 GB |
| diskann_r64 | DiskANN | R=64, l_ib=200 | 471.3s | 4.2 GB |

---

## Serial Results (Single-Thread)

HNSW continues to dominate in single-threaded performance — same as Rounds 1-3.

| Algorithm | Param | QPS | Recall@10 | P50 (ms) | P99 (ms) |
|-----------|------:|----:|----------:|---------:|---------:|
| hnsw_m32 | 10 | 1,080 | 0.8932 | 0.89 | 1.50 |
| hnsw_m32 | 20 | 792 | 0.9472 | 1.24 | 2.08 |
| hnsw_m32 | 40 | 524 | 0.9778 | 1.90 | 2.87 |
| hnsw_m32 | 64 | 368 | 0.9875 | 2.72 | 3.89 |
| hnsw_m32 | 100 | 260 | 0.9919 | 3.87 | 5.46 |
| hnsw_m32 | 128 | 207 | 0.9947 | 4.89 | 6.86 |
| hnsw_m32 | 200 | 140 | 0.9971 | 7.21 | 10.32 |
| hnsw_m32 | 256 | 112 | 0.9979 | 8.96 | 12.54 |
| hnsw_m32 | 400 | 75 | 0.9984 | 13.59 | 18.56 |
| hnsw_m32 | 512 | 60 | 0.9990 | 16.97 | 23.13 |
| diskann_r32 | 10 | 849 | 0.8901 | 1.14 | 1.73 |
| diskann_r32 | 20 | 678 | 0.9355 | 1.45 | 2.16 |
| diskann_r32 | 30 | 568 | 0.9522 | 1.74 | 2.50 |
| diskann_r32 | 50 | 431 | 0.9697 | 2.31 | 3.08 |
| diskann_r32 | 75 | 331 | 0.9791 | 3.02 | 3.82 |
| diskann_r32 | 100 | 267 | 0.9846 | 3.77 | 4.72 |
| diskann_r32 | 150 | 192 | 0.9900 | 5.27 | 6.61 |
| diskann_r32 | 200 | 148 | 0.9921 | 6.83 | 8.67 |
| diskann_r32 | 300 | 97 | 0.9949 | 10.45 | 13.82 |
| diskann_r32 | 400 | 70 | 0.9961 | 14.47 | 19.48 |
| diskann_r64 | 10 | 535 | 0.9407 | 1.82 | 2.86 |
| diskann_r64 | 20 | 430 | 0.9693 | 2.30 | 3.45 |
| diskann_r64 | 30 | 355 | 0.9810 | 2.79 | 4.12 |
| diskann_r64 | 50 | 259 | 0.9884 | 3.85 | 5.32 |
| diskann_r64 | 75 | 190 | 0.9918 | 5.27 | 7.29 |
| diskann_r64 | 100 | 150 | 0.9932 | 6.64 | 9.31 |
| diskann_r64 | 150 | 101 | 0.9964 | 9.78 | 14.47 |
| diskann_r64 | 200 | 74 | 0.9970 | 13.45 | 19.99 |
| diskann_r64 | 300 | 47 | 0.9983 | 21.48 | 32.55 |
| diskann_r64 | 400 | 33 | 0.9986 | 30.29 | 46.52 |

---

## Concurrent Results — The Main Event

### Peak QPS at Concurrency=50 (sweet spot before contention)

| Algorithm | Param | Recall@10 | QPS (C=1) | QPS (C=50) | Scaling Factor |
|-----------|------:|----------:|----------:|-----------:|---------------:|
| **hnsw_m32** | 10 | 0.893 | 1,080 | **12,244** | **11.3x** |
| **hnsw_m32** | 40 | 0.978 | 511 | **9,498** | **18.6x** |
| **hnsw_m32** | 100 | 0.992 | 254 | **5,626** | **22.2x** |
| **hnsw_m32** | 200 | 0.997 | 138 | **3,794** | **27.5x** |
| diskann_r32 | 10 | 0.890 | 843 | 10,764 | 12.8x |
| diskann_r32 | 50 | 0.970 | 429 | 7,210 | 16.8x |
| diskann_r32 | 100 | 0.985 | 260 | 5,006 | 19.3x |
| diskann_r32 | 200 | 0.992 | 144 | 3,169 | 22.0x |
| diskann_r64 | 10 | 0.941 | 552 | 8,865 | 16.1x |
| diskann_r64 | 50 | 0.988 | 262 | 4,924 | 18.8x |
| diskann_r64 | 100 | 0.994 | 151 | 3,281 | 21.7x |
| diskann_r64 | 200 | 0.997 | 75 | 1,567 | 20.9x |

### HNSW vs DiskANN at C=100 (High Concurrency Comparison)

At comparable recall levels:

| Recall Target | HNSW QPS | DiskANN R=32 QPS | DiskANN R=64 QPS | HNSW Advantage |
|:-------------:|---------:|-----------------:|-----------------:|:--------------:|
| ~0.89 | 11,815 | 10,334 | 9,279 | +14% / +27% |
| ~0.95 | 11,295 | 9,460 | — | +19% |
| ~0.978 | 10,185 | 6,411 | 6,795 | +50% / +50% |
| ~0.988 | 6,544 | 5,882 | 5,797 | +11% / +13% |
| ~0.992 | 5,434 | 4,276 | 4,257 | +27% / +28% |
| ~0.995 | 3,802 | 3,198 | 3,285 | +16% / +16% |
| ~0.998 | 2,939 | 2,069 | 2,206 | +33% / +33% |
| ~0.999 | 1,965 | 1,459 | 1,565 | +26% / +26% |

### Concurrency Scaling Profile (at ~0.99 recall)

| Concurrency | hnsw_m32 (ef=100) | diskann_r32 (l=150) | diskann_r64 (l=75) |
|:-----------:|------------------:|--------------------:|-------------------:|
| C=1 | 254 | 186 | 192 |
| C=10 | 2,197 (8.7x) | 1,796 (9.7x) | 1,839 (9.6x) |
| C=50 | 5,626 (22.2x) | 4,160 (22.4x) | 4,221 (22.0x) |
| C=100 | 6,544 (25.8x) | 4,276 (23.0x) | 4,257 (22.2x) |

---

## Key Findings

### 1. HNSW Wins at All Concurrency Levels

Contrary to expectations, **HNSW outperforms DiskANN at every concurrency level and recall target** on this in-memory 1M workload. The gap ranges from +11% to +50% at C=100 depending on recall level.

### 2. All Algorithms Scale Nearly Linearly to C=50

All three indexes achieve **18-27x throughput gains** going from C=1 to C=50, demonstrating PostgreSQL's ability to parallelise queries across the 32 vCPUs. The scaling curve flattens between C=50 and C=100, suggesting CPU saturation.

### 3. DiskANN Has Slightly Better Scaling Ratios But Lower Absolute QPS

DiskANN achieves comparable scaling factors (22-23x at C=100) but starts from a lower single-thread baseline, so it never catches HNSW in absolute throughput.

### 4. Tail Latency Under Load

At C=100, P99 latencies range from 31-137ms (HNSW) and 34-314ms (DiskANN R=64). DiskANN R=64 shows notably higher tail latency at high concurrency with high search params.

### 5. Recall Is Consistent Under Concurrency

Recall@10 remains stable (within ±0.001) across all concurrency levels, confirming the indexes produce correct results under concurrent access.

---

## Why HNSW Still Wins Under Concurrency

**This 1M dataset fits entirely in RAM.** Both HNSW and DiskANN are operating as pure in-memory structures. DiskANN's architectural advantages — sequential I/O patterns, SSD-optimized graph traversal, compressed nodes — only manifest when the index exceeds available memory and requires disk I/O.

On a 128GB VM with a 4GB index, every graph hop is a memory access regardless of algorithm. HNSW's hierarchical skip-list entry provides faster convergence per query, translating to both higher single-thread QPS and higher concurrent QPS.

**To see DiskANN shine, you need:**
- Dataset size >> available RAM (e.g., 100M+ vectors on this VM)
- Or reduced shared_buffers to force disk I/O
- Or PQ-compressed index where DiskANN's SSD-streaming graph walk gives real benefit

---

## PostgreSQL Configuration

```
shared_buffers = 32GB
effective_cache_size = 96GB
work_mem = 1GB
maintenance_work_mem = 32GB
max_worker_processes = 32
max_parallel_workers = 32
max_parallel_maintenance_workers = 28
effective_io_concurrency = 200
random_page_cost = 1.1
huge_pages = on
wal_level = minimal
synchronous_commit = off
full_page_writes = off
jit = off
```

---

## Plots

| # | Plot | Description |
|---|------|-------------|
| 00 | `00_config_summary.png` | Full configuration table |
| 01 | `01_recall_vs_qps.png` | Classic Recall vs QPS (serial) |
| 02 | `02_build_time_and_size.png` | Build time and index size comparison |
| 03 | `03_recall_qps_bubble.png` | Bubble chart (serial) |
| 04 | `04_recall_vs_p50.png` | Recall vs P50 latency |
| 05 | `05_recall_vs_p95.png` | Recall vs P95 latency |
| 06 | `06_recall_vs_p99.png` | Recall vs P99 latency |
| 07 | `07_recall_vs_p999.png` | Recall vs P99.9 latency |
| 08 | `08_combined_latency.png` | Combined latency percentiles |
| 09 | `09_concurrent_qps.png` | Recall vs QPS at each concurrency level |
| 10 | `10_concurrent_scaling.png` | QPS vs concurrency level per algorithm |

---

## Files

- `benchmark_results.json` — Full results in JSON format
- `benchmark_run.log` — Complete benchmark log
- `00-10_*.png` — 11 diagnostic plots
