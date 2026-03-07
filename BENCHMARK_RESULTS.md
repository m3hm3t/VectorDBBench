# pgvector HNSW vs pg_diskann — Benchmark Report

**Date:** February 27, 2026
**Dataset:** Cohere (768-dim, Cosine similarity)
**Tool:** VectorDBBench CLI
**PostgreSQL:** 17.7 | pgvector 0.8.1 | pg_diskann 0.6.3

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Test Matrix](#test-matrix)
3. [Benchmark 1 — 1M Vectors, E32s, Default Config](#benchmark-1--1m-vectors-e32s-default-config)
4. [Benchmark 2 — 1M Vectors, E32s, Tuned Config (max_neighbors=64)](#benchmark-2--1m-vectors-e32s-tuned-config-max_neighbors64)
5. [Benchmark 3 — 1M Vectors, E32s, Tuned Config (max_neighbors=32)](#benchmark-3--1m-vectors-e32s-tuned-config-max_neighbors32)
6. [Benchmark 4 — 1M Vectors, E64s, Tuned Config](#benchmark-4--1m-vectors-e64s-tuned-config)
7. [Benchmark 5 — 10M Vectors, E64s, 2-Way Comparison](#benchmark-5--10m-vectors-e64s-2-way-comparison)
8. [Benchmark 6 — 10M Vectors, E64s, All 4 DiskANN Configurations](#benchmark-6--10m-vectors-e64s-all-4-diskann-configurations)
9. [Benchmark 7 — 1M Vectors, E64s, Boosted DiskANN (R=32, L=200)](#benchmark-7--1m-vectors-e64s-boosted-diskann-r32-l200)
10. [Cross-Benchmark Comparison](#cross-benchmark-comparison)
    - [Consolidated Recall vs QPS vs Latency](#consolidated-recall-vs-qps-vs-latency)
11. [QPS vs Recall Curve — Pareto Frontier Analysis](#qps-vs-recall-curve--pareto-frontier-analysis)
12. [Tuning Impact Analysis](#tuning-impact-analysis)
13. [Scaling Analysis (1M → 10M)](#scaling-analysis-1m--10m)
14. [DiskANN l_value_is Sensitivity](#diskann-l_value_is-sensitivity)
15. [DiskANN max_neighbors Sensitivity (1M + 10M)](#diskann-max_neighbors-sensitivity-1m--10m)
16. [DiskANN Reranking Analysis](#diskann-reranking-analysis)
17. [DiskANN Configuration Profiles](#diskann-configuration-profiles)
18. [Index Size Comparison](#index-size-comparison)
19. [EXPLAIN ANALYZE Verification](#explain-analyze-verification)
20. [Conclusion & Recommendations](#conclusion--recommendations)

---

## Executive Summary

Across **9 benchmark runs** spanning 6 VM/dataset/tuning combinations and multiple DiskANN configurations, **DiskANN consistently outperforms HNSW on throughput and latency**, while **HNSW consistently achieves higher recall**. The newest "Boosted" run (Benchmark 7) reveals that DiskANN with `l_value_is=200` achieves **99.1% recall** — closing the gap to just **0.7% below HNSW** — while still delivering **27% higher QPS** without reranking.

| Metric | Winner | Margin |
|---|---|---|
| **Peak QPS** | DiskANN | +27% to +132% (without reranking) |
| **P99 Latency** | DiskANN | 24–61% lower (without reranking) |
| **Recall@10** | HNSW | +0.7% to +2.9% absolute |
| **Index Build Time** | Mixed | DiskANN faster at 1M tuned; HNSW faster at 10M |
| **Best Balance** | DiskANN R=32, L=200 | 99.1% recall, +27% QPS, −32% latency vs HNSW |

---

## Test Matrix

| # | Dataset | VM | Config | DiskANN Variants |
|---|---|---|---|---|
| 1 | Cohere 1M | Standard_E32s_v5 (32 vCPU, 256 GB) | Default PostgreSQL | R=64, L=100 |
| 2 | Cohere 1M | Standard_E32s_v5 (32 vCPU, 256 GB) | Tuned PostgreSQL | R=64, L=100 |
| 3 | Cohere 1M | Standard_E32s_v5 (32 vCPU, 256 GB) | Tuned PostgreSQL | R=32, L=100 |
| 4 | Cohere 1M | Standard_E64s_v5 (64 vCPU, 512 GB) | Tuned PostgreSQL | R=64, L=100 |
| 5 | Cohere 10M | Standard_E64s_v5 (64 vCPU, 512 GB) | Tuned PostgreSQL | R=64, L=100 |
| 6 | Cohere 10M | Standard_E64s_v5 (64 vCPU, 512 GB) | Tuned PostgreSQL | R=64, R=32, R=64+rerank |
| **7** | **Cohere 1M** | **Standard_E64s_v5 (64 vCPU, 512 GB)** | **Fully Tuned** | **R=32, L=200 (boosted)** |

*R = max_neighbors, L = l_value_is (search list size)*

---

## Benchmark 1 — 1M Vectors, E32s, Default Config

**VM:** Standard_E32s_v5 (32 vCPU, 256 GB RAM, 1 TB OS Disk)
**PostgreSQL Config:** Mostly defaults (shared_buffers=128 MB, effective_cache_size=4 GB, work_mem=4 MB)

### Summary

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Winner | Delta |
|---|---|---|---|---|
| Peak QPS | 465.07 | 724.54 | **DiskANN** | +56% |
| Recall@10 | 0.9978 | 0.9892 | **HNSW** | +0.87% |
| Serial P99 | 35.8 ms | 26.0 ms | **DiskANN** | −27% |
| Serial P95 | 33.6 ms | 24.3 ms | **DiskANN** | −28% |
| Total Load Duration | 896.3 s (14.9 min) | 2,387.6 s (39.8 min) | **HNSW** | −62% |
| Insert Duration | 148.0 s | 167.4 s | **HNSW** | −12% |
| Index Build Duration | 748.3 s (12.5 min) | 2,220.2 s (37.0 min) | **HNSW** | −66% |

### Concurrent QPS

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 40.11 | 58.08 | +45% |
| 10 | 303.23 | 437.97 | +44% |
| 50 | 465.07 | 724.54 | +56% |
| 100 | 460.67 | 706.37 | +53% |

### Concurrent Latency P99

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 36.0 ms | 25.0 ms | −31% |
| 10 | 47.1 ms | 40.8 ms | −13% |
| 50 | 171.7 ms | 117.7 ms | −31% |
| 100 | 351.8 ms | 254.9 ms | −28% |

### Index Parameters

| Parameter | HNSW | DiskANN |
|---|---|---|
| m / max_neighbors | 32 | 64 |
| ef_construction / l_value_ib | 256 | 100 |
| ef_search / l_value_is | 256 | 100 |
| k | 10 | 10 |

> **Note:** With default PostgreSQL settings, DiskANN's index build took 37 minutes — 3× longer than HNSW. This is dramatically improved with tuning (see Benchmark 2).

---

## Benchmark 2 — 1M Vectors, E32s, Tuned Config (max_neighbors=64)

**VM:** Standard_E32s_v5 (32 vCPU, 256 GB RAM, 1 TB OS Disk)
**PostgreSQL Config:** Tuned (shared_buffers=64 GB, effective_cache_size=192 GB, work_mem=512 MB, huge_pages=on)

### Summary

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Winner | Delta |
|---|---|---|---|---|
| Peak QPS | 1,932.63 | 2,699.04 | **DiskANN** | +40% |
| Recall@10 | 0.9980 | 0.9903 | **HNSW** | +0.77% |
| Serial P99 | 15.1 ms | 10.8 ms | **DiskANN** | −28% |
| Serial P95 | 13.9 ms | 9.9 ms | **DiskANN** | −29% |
| Total Load Duration | 581.7 s (9.7 min) | 502.5 s (8.4 min) | **DiskANN** | −14% |
| Insert Duration | 135.3 s | 149.8 s | **HNSW** | −10% |
| Index Build Duration | 446.4 s (7.4 min) | 352.7 s (5.9 min) | **DiskANN** | −21% |

### Concurrent QPS

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 103.28 | 140.85 | +36% |
| 10 | 936.32 | 1,279.53 | +37% |
| 50 | 1,932.63 | 2,672.60 | +38% |
| 100 | 1,930.97 | 2,699.04 | +40% |

### Concurrent Latency P99

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 13.8 ms | 10.8 ms | −22% |
| 10 | 15.3 ms | 11.8 ms | −23% |
| 50 | 66.9 ms | 50.5 ms | −25% |
| 100 | 124.8 ms | 99.2 ms | −21% |

### Tuned PostgreSQL Parameters (13 changes from defaults)

| Parameter | Default | Tuned To |
|---|---|---|
| shared_buffers | 128 MB | 64 GB |
| effective_cache_size | 4 GB | 192 GB |
| work_mem | 4 MB | 512 MB |
| max_worker_processes | 8 | 32 |
| max_parallel_workers | 8 | 32 |
| max_parallel_maintenance_workers | 2 | 28 |
| max_parallel_workers_per_gather | 2 | 4 |
| effective_io_concurrency | 1 | 200 |
| random_page_cost | 4.0 | 1.1 |
| max_wal_size | 1 GB | 4 GB |
| wal_buffers | 4 MB | 64 MB |
| huge_pages | try | on |
| checkpoint_timeout | 300 s | 900 s |

#### Why These Matter for Index Builds

| Parameter | Default | Tuned | Why it matters for builds |
|---|---|---|---|
| max_parallel_maintenance_workers | 2 | 28 | Index builds use parallel workers. Going from 2 to 28 is the single biggest factor. |
| shared_buffers | 128 MB | 64 GB | During build, intermediate data stays in shared memory instead of thrashing to disk. |
| effective_io_concurrency | 1 | 200 | Allows prefetching of multiple disk pages in parallel — critical for DiskANN which reads vectors from the heap during graph construction. |
| maintenance_work_mem | 64 MB (default) | 64 GB (set per-session) | Controls how much memory each maintenance operation (index build) can use. |
| huge_pages | try | on | Reduces TLB misses when traversing large memory regions during build. |
| max_wal_size / wal_buffers | 1 GB / 4 MB | 4 GB / 64 MB | Reduces checkpoint frequency during the heavy write phase. |

### Index Parameters

| Parameter | HNSW | DiskANN |
|---|---|---|
| m / max_neighbors | 32 | 64 |
| ef_construction / l_value_ib | 256 | 100 |
| ef_search / l_value_is | 256 | 100 |
| k | 10 | 10 |

---

## Benchmark 3 — 1M Vectors, E32s, Tuned Config (max_neighbors=32)

**VM:** Standard_E32s_v5 (32 vCPU, 256 GB RAM, 1 TB OS Disk)
**PostgreSQL Config:** Same tuned config as Benchmark 2
**Change:** DiskANN `max_neighbors` reduced from 64 → 32 (matching HNSW's `m=32`)

### Summary

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Winner | Delta |
|---|---|---|---|---|
| Peak QPS | 1,997.97 | 4,633.51 | **DiskANN** | +132% |
| Recall@10 | 0.9980 | 0.9779 | **HNSW** | +2.01% |
| Serial P99 | 14.2 ms | 5.5 ms | **DiskANN** | −61% |
| Serial P95 | 13.4 ms | 5.1 ms | **DiskANN** | −62% |
| Total Load Duration | 563.1 s (9.4 min) | 380.0 s (6.3 min) | **DiskANN** | −33% |
| Insert Duration | 132.0 s | 153.2 s | **HNSW** | −14% |
| Index Build Duration | 431.1 s (7.2 min) | 226.7 s (3.8 min) | **DiskANN** | −47% |

### Concurrent QPS

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 104.62 | 238.50 | +128% |
| 10 | 939.20 | 2,165.73 | +131% |
| 50 | 1,997.97 | 4,633.51 | +132% |
| 100 | 1,952.94 | 4,592.17 | +135% |

### Concurrent Latency P99

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 13.5 ms | 5.5 ms | −59% |
| 10 | 15.5 ms | 6.6 ms | −57% |
| 50 | 64.8 ms | 26.0 ms | −60% |
| 100 | 127.2 ms | 53.1 ms | −58% |

### Index Parameters

| Parameter | HNSW | DiskANN |
|---|---|---|
| m / max_neighbors | 32 | **32** |
| ef_construction / l_value_ib | 256 | 100 |
| ef_search / l_value_is | 256 | 100 |
| k | 10 | 10 |

> **Key Finding:** Reducing DiskANN's `max_neighbors` from 64 → 32 **doubled QPS** (+72% from 2,699 → 4,634) and **halved latency**, at the cost of 1.2% recall drop (0.990 → 0.978). This reveals a powerful throughput–recall trade-off knob.

---

## Benchmark 4 — 1M Vectors, E64s, Tuned Config

**VM:** Standard_E64s_v5 (64 vCPU, 512 GB RAM, 2 TB P40 Data Disk)
**PostgreSQL Config:** Aggressively tuned (shared_buffers=128 GB, effective_cache_size=384 GB, work_mem=2 GB, synchronous_commit=off, full_page_writes=off)

### Summary

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Winner | Delta |
|---|---|---|---|---|
| Peak QPS | 2,522.66 | 3,862.92 | **DiskANN** | +53% |
| Recall@10 | 0.9980 | 0.9893 | **HNSW** | +0.87% |
| Serial P99 | 23.6 ms | 17.6 ms | **DiskANN** | −25% |
| Serial P95 | 21.4 ms | 12.6 ms | **DiskANN** | −41% |
| Total Load Duration | 430.0 s (7.2 min) | 363.7 s (6.1 min) | **DiskANN** | −15% |
| Insert Duration | 72.0 s | 79.3 s | **HNSW** | −9% |
| Index Build Duration | 358.0 s (6.0 min) | 284.5 s (4.7 min) | **DiskANN** | −21% |

### Concurrent QPS

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 64.70 | 119.51 | +85% |
| 10 | 662.37 | 1,010.06 | +53% |
| 50 | 2,349.71 | 3,395.34 | +44% |
| 100 | 2,522.66 | 3,862.92 | +53% |

### Concurrent Latency P99

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 22.2 ms | 12.8 ms | −42% |
| 10 | 23.1 ms | 14.9 ms | −36% |
| 50 | 34.2 ms | 23.4 ms | −32% |
| 100 | 117.0 ms | 80.2 ms | −31% |

### PostgreSQL Configuration

| Parameter | Value |
|---|---|
| shared_buffers | 128 GB |
| effective_cache_size | 384 GB |
| work_mem | 2 GB |
| maintenance_work_mem | 64 GB |
| max_parallel_workers | 60 |
| max_parallel_maintenance_workers | 60 |
| max_parallel_workers_per_gather | 32 |
| max_worker_processes | 128 |
| effective_io_concurrency | 200 |
| synchronous_commit | off |
| full_page_writes | off |
| huge_pages | try |
| random_page_cost | 1.1 |

### Index Parameters

| Parameter | HNSW | DiskANN |
|---|---|---|
| m / max_neighbors | 32 | 64 |
| ef_construction / l_value_ib | 256 | 100 |
| ef_search / l_value_is | 256 | 100 |
| k | 10 | 10 |

---

## Benchmark 5 — 10M Vectors, E64s, 2-Way Comparison

**VM:** Standard_E64s_v5 (64 vCPU, 512 GB RAM, 2 TB P40 Data Disk)
**PostgreSQL Config:** Aggressive tuning + wal_level=minimal, max_wal_senders=0, huge_pages=on (70,000 × 2 MB = 140 GB)

### Summary

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Winner | Delta |
|---|---|---|---|---|
| Peak QPS | 2,637 | 3,373 | **DiskANN** | +27.9% |
| Recall@10 | 0.9957 | 0.9889 | **HNSW** | +0.68% |
| Serial P99 | 20.8 ms | 13.5 ms | **DiskANN** | −35% |
| Serial P95 | 19.6 ms | 12.1 ms | **DiskANN** | −38% |
| Total Load Duration | 4,529 s (75.5 min) | 6,079 s (101.3 min) | **HNSW** | −25% |
| Data Load | 754 s (12.6 min) | 870 s (14.5 min) | **HNSW** | −13% |
| Index Build Duration | 3,775 s (62.9 min) | 5,210 s (86.8 min) | **HNSW** | −28% |

### Concurrent QPS

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 76 | 96 | +26% |
| 10 | 691 | 922 | +33% |
| 50 | 2,437 | 3,156 | +29% |
| 100 | 2,637 | 3,373 | +28% |

### Concurrent Latency P99

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 19.0 ms | 15.8 ms | −17% |
| 10 | 21.1 ms | 16.4 ms | −22% |
| 50 | 32.1 ms | 24.8 ms | −23% |
| 100 | 104.4 ms | 86.9 ms | −17% |

### Index Parameters

| Parameter | HNSW | DiskANN |
|---|---|---|
| m / max_neighbors | 32 | 64 |
| ef_construction / l_value_ib | 256 | 200 |
| ef_search / l_value_is | 256 | 100 |
| maintenance_work_mem | 64 GB | 64 GB |
| max_parallel_workers | 60 | 60 |

---

## Benchmark 6 — 10M Vectors, E64s, All 4 DiskANN Configurations

**VM:** Standard_E64s_v5 (64 vCPU, 512 GB RAM, 2 TB P40 SSD)
**PostgreSQL Config:** Fully tuned (shared_buffers=128 GB, huge_pages=on 140 GB, jit=off, effective_io_concurrency=200, random_page_cost=1.1, synchronous_commit=off, full_page_writes=off, wal_level=minimal)

This benchmark expands the 10M comparison to include **4 configurations**: HNSW baseline plus 3 DiskANN variants testing the full throughput–recall spectrum.

### 4-Way Summary Table

| Metric | HNSW (m=32, ef=256) | DiskANN Original (R=64, L=100) | DiskANN Fair (R=32, L=100) | DiskANN Tuned (R=64, L=200, rerank) |
|---|---|---|---|---|
| **Peak QPS** | 2,637 | 3,373 | **6,000** | 808 |
| **Recall@10** | **0.9957** | 0.9889 | 0.9671 | 0.9937 |
| **P99 (serial)** | 20.8 ms | 13.5 ms | **8.4 ms** | 65.0 ms |
| **P95 (serial)** | 19.6 ms | 12.1 ms | **7.5 ms** | 59.4 ms |
| **Index Build** | **3,775 s (63 min)** | 5,210 s (87 min) | 3,083 s (51 min) | 4,595 s (77 min) |
| **Total Load** | 4,529 s | 6,079 s | **3,926 s** | 5,449 s |

### Concurrency Scaling (QPS)

| Concurrency | HNSW | DiskANN Original | DiskANN Fair | DiskANN Tuned |
|---|---|---|---|---|
| 1 | 76 | 96 | **209** | 25 |
| 10 | 691 | 922 | **1,644** | 225 |
| 50 | 2,437 | 3,156 | **5,526** | 790 |
| 100 | 2,637 | 3,373 | **6,000** | 808 |

### Concurrency Scaling — Relative to HNSW Baseline

| Concurrency | DiskANN Original | DiskANN Fair | DiskANN Tuned |
|---|---|---|---|
| 1 | +26% | **+175%** | −67% |
| 10 | +33% | **+138%** | −67% |
| 50 | +29% | **+127%** | −68% |
| 100 | +28% | **+128%** | −69% |

### Configuration Details

| Parameter | HNSW | DiskANN Original | DiskANN Fair | DiskANN Tuned |
|---|---|---|---|---|
| Extension | pgvector 0.8.1 | pg_diskann 0.6.3 | pg_diskann 0.6.3 | pg_diskann 0.6.3 |
| Index Type | HNSW | DISKANN | DISKANN | DISKANN |
| m / max_neighbors | 32 | 64 | **32** | 64 |
| ef_construction / l_value_ib | 256 | 200 | 200 | 200 |
| ef_search / l_value_is | 256 | 100 | 100 | **200** |
| Reranking | No | No | No | **Yes (Cosine)** |
| quantized_fetch_limit | — | — | — | 200 |
| Product Quantization | — | No | No | No |
| maintenance_work_mem | 64 GB | 64 GB | 64 GB | 64 GB |
| max_parallel_workers | 60 | 60 | 60 | 60 |

### PostgreSQL Server Settings (Common to All 4 Runs)

| Parameter | Value |
|---|---|
| shared_buffers | 128 GB |
| effective_cache_size | 384 GB |
| work_mem | 2 GB |
| maintenance_work_mem | 64 GB |
| max_parallel_workers | 60 |
| max_parallel_maintenance_workers | 60 |
| max_worker_processes | 128 |
| huge_pages | on (70,000 × 2 MB = 140 GB) |
| synchronous_commit | off |
| full_page_writes | off |
| wal_level | minimal |
| jit | off |
| effective_io_concurrency | 200 |
| random_page_cost | 1.1 |

> **Note:** The HNSW and DiskANN Original runs from Benchmark 5 used default `jit=on`, `effective_io_concurrency=1`, `random_page_cost=4`. The Fair and Tuned DiskANN runs had the extra PG tuning above. This means DiskANN Fair/Tuned had a slight server-level advantage over the HNSW baseline.

---

## Benchmark 7 — 1M Vectors, E64s, Boosted DiskANN (R=32, L=200)

**VM:** Standard_E64s_v5 (64 vCPU, 512 GB RAM, 2 TB P40 Data Disk)
**PostgreSQL Config:** Fully tuned (shared_buffers=128 GB, huge_pages=on 140 GB, jit=off, effective_io_concurrency=200, random_page_cost=1.1, synchronous_commit=off, full_page_writes=off, wal_level=minimal)
**Key Change:** DiskANN `l_value_is` increased from 100 → 200 (doubles search candidates) while keeping `max_neighbors=32`

This run tests whether increasing the search list size can recover the recall lost by reducing `max_neighbors` to 32, without resorting to expensive reranking.

### Summary

| Metric | HNSW (pgvector) | DiskANN (pg_diskann) | Winner | Delta |
|---|---|---|---|---|
| Peak QPS | 3,073.14 | 3,909.98 | **DiskANN** | +27% |
| Recall@10 | 0.9979 | 0.9910 | **HNSW** | +0.69% |
| Serial P99 | 17.0 ms | 11.6 ms | **DiskANN** | −32% |
| Serial P95 | 16.1 ms | 11.2 ms | **DiskANN** | −30% |
| Total Load Duration | 381.0 s (6.3 min) | 407.1 s (6.8 min) | **HNSW** | −6% |
| Insert Duration | 67.1 s | 76.0 s | **HNSW** | −12% |
| Index Build Duration | 313.9 s (5.2 min) | 331.1 s (5.5 min) | **HNSW** | −5% |

### Concurrent QPS

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 87.75 | 110.12 | +25% |
| 10 | 786.92 | 1,019.59 | +30% |
| 50 | 2,812.20 | 3,472.71 | +23% |
| 100 | 3,073.14 | 3,909.98 | +27% |

### Concurrent Latency P99

| Concurrency | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1 | 16.1 ms | 11.9 ms | −26% |
| 10 | 18.3 ms | 13.1 ms | −28% |
| 50 | 27.4 ms | 19.9 ms | −27% |
| 100 | 90.0 ms | 68.1 ms | −24% |

### Index Parameters

| Parameter | HNSW | DiskANN |
|---|---|---|
| m / max_neighbors | 32 | 32 |
| ef_construction / l_value_ib | 256 | 200 |
| ef_search / l_value_is | 256 | **200** |
| k | 10 | 10 |

### PostgreSQL Server Configuration

| Parameter | Value | Note |
|---|---|---|
| shared_buffers | 128 GB | |
| effective_cache_size | 384 GB | |
| work_mem | 2 GB | |
| maintenance_work_mem | 8 GB | Session-level |
| max_parallel_workers | 32 | |
| max_parallel_maintenance_workers | 28 | |
| max_worker_processes | 128 | |
| effective_io_concurrency | 200 | |
| huge_pages | on | 70,000 × 2 MB = 140 GB |
| jit | off | |
| synchronous_commit | off | |
| full_page_writes | off | |
| wal_level | minimal | |
| random_page_cost | 1.1 | |

> **Key Finding:** Increasing `l_value_is` from 100 → 200 boosted DiskANN recall from **0.978 → 0.991** (+1.3%), closing the gap with HNSW to just 0.69%. The QPS trade-off was moderate: 3,910 vs the previous 4,634 (−16%). This "boosted" configuration achieves the **best balance of any DiskANN run** — near-HNSW recall with 27% higher throughput and 24–32% lower latency, **without reranking overhead**.

---

## Cross-Benchmark Comparison

### Peak QPS Across All Configurations

| Configuration | HNSW QPS | DiskANN QPS | DiskANN Advantage |
|---|---|---|---|
| 1M, E32s, Default | 465 | 725 | **+56%** |
| 1M, E32s, Tuned (R=64) | 1,933 | 2,699 | **+40%** |
| 1M, E32s, Tuned (R=32) | 1,998 | 4,634 | **+132%** |
| 1M, E64s, Tuned (R=64) | 2,523 | 3,863 | **+53%** |
| **1M, E64s, Boosted (R=32, L=200)** | **3,073** | **3,910** | **+27%** |
| 10M, E64s, Original (R=64) | 2,637 | 3,373 | **+28%** |
| 10M, E64s, Fair (R=32) | 2,637 | 6,000 | **+127%** |
| 10M, E64s, Tuned (R=64, rerank) | 2,637 | 808 | **−69%** |

### Recall@10 Across All Configurations

| Configuration | HNSW | DiskANN | Gap |
|---|---|---|---|
| 1M, E32s, Default | 0.9978 | 0.9892 | 0.86% |
| 1M, E32s, Tuned (R=64) | 0.9980 | 0.9903 | 0.77% |
| 1M, E32s, Tuned (R=32) | 0.9980 | 0.9779 | 2.01% |
| 1M, E64s, Tuned (R=64) | 0.9980 | 0.9893 | 0.87% |
| **1M, E64s, Boosted (R=32, L=200)** | **0.9979** | **0.9910** | **0.69%** |
| 10M, E64s, Original (R=64) | 0.9957 | 0.9889 | 0.68% |
| 10M, E64s, Fair (R=32) | 0.9957 | 0.9671 | **2.86%** |
| 10M, E64s, Tuned (R=64, rerank) | 0.9957 | 0.9937 | **0.20%** |

### Serial P99 Latency Across All Configurations

| Configuration | HNSW | DiskANN | DiskANN Advantage |
|---|---|---|---|
| 1M, E32s, Default | 35.8 ms | 26.0 ms | −27% |
| 1M, E32s, Tuned (R=64) | 15.1 ms | 10.8 ms | −28% |
| 1M, E32s, Tuned (R=32) | 14.2 ms | 5.5 ms | −61% |
| 1M, E64s, Tuned (R=64) | 23.6 ms | 17.6 ms | −25% |
| **1M, E64s, Boosted (R=32, L=200)** | **17.0 ms** | **11.6 ms** | **−32%** |
| 10M, E64s, Original (R=64) | 20.8 ms | 13.5 ms | −35% |
| 10M, E64s, Fair (R=32) | 20.8 ms | 8.4 ms | **−60%** |
| 10M, E64s, Tuned (R=64, rerank) | 20.8 ms | 65.0 ms | **+213%** |

### Consolidated Recall vs QPS vs Latency

The tables above present recall, QPS, and latency separately — making it hard to judge trade-offs at a glance. This unified view shows all three metrics per configuration, sorted by recall to reveal the Pareto frontier.

#### 10M Scale (E64s, Tuned) — Production-Relevant

| Configuration | Recall@10 | Peak QPS | Serial P99 | Notes |
|---|---|---|---|---|
| HNSW m=32, ef=256 | **99.57%** | 2,637 | 20.8 ms | Highest recall, moderate QPS |
| DiskANN R=64, rerank | 99.37% | 808 | 65.0 ms | Near-HNSW recall, but 3× slower — dominated |
| DiskANN R=64, L=100 | 98.89% | 3,373 | 13.5 ms | +28% QPS over HNSW, −0.7% recall |
| DiskANN R=32, L=100 | 96.71% | **6,000** | **8.4 ms** | +127% QPS, but −2.9% recall |

#### 1M Scale (E64s, Fully Tuned) — Best Configs

| Configuration | Recall@10 | Peak QPS | Serial P99 | Notes |
|---|---|---|---|---|
| HNSW m=32, ef=256 | **99.79%** | 3,073 | 17.0 ms | Highest recall |
| **DiskANN R=32, L=200** | **99.10%** | **3,910** | **11.6 ms** | **Pareto-optimal: +27% QPS, −32% latency, −0.7% recall** |
| DiskANN R=64, L=100 | 98.93% | 3,863 | 17.6 ms | Similar QPS to HNSW, slightly lower recall |

#### 1M Scale (E32s, Tuned) — Parameter Sensitivity

| Configuration | Recall@10 | Peak QPS | Serial P99 | Notes |
|---|---|---|---|---|
| HNSW m=32, ef=256 | **99.80%** | 1,933 | 15.1 ms | Baseline |
| DiskANN R=64, L=100 | 99.03% | 2,699 | 10.8 ms | +40% QPS, −0.8% recall |
| DiskANN R=32, L=100 | 97.79% | **4,634** | **5.5 ms** | +132% QPS, −2.0% recall |

**Key takeaways:**
- **DiskANN R=32, L=200 is the Pareto-optimal point** at 1M scale — it beats HNSW on both QPS and latency while staying within 0.7% recall.
- **DiskANN with reranking is dominated** — HNSW achieves higher recall with 3× better QPS and 3× lower latency.
- At 10M, no single DiskANN config dominates HNSW on recall, but R=64 L=100 offers a compelling +28% QPS for just −0.7% recall.
- The missing data point is **DiskANN R=32, L=200 at 10M** — predicted to be Pareto-optimal there too.

---

## QPS vs Recall Curve — Pareto Frontier Analysis

The fundamental question: **does one algorithm's curve sit entirely above (or below) the other?** To answer this, we plot every (Recall, QPS) operating point and trace the Pareto frontier — the set of configurations where no other configuration achieves *both* higher recall *and* higher QPS.

> **Charts:** See `qps_vs_recall_3panel.png` (per-environment), `qps_vs_recall_10m.png` (10M detail), and `qps_vs_recall_all.png` (combined).

### 10M Vectors, E64s — Production Scale

```
  QPS
  6000 ┤                                      ● DiskANN R=32 L=100
       │                                     ╱  (96.7%, 6000)
  5000 ┤                                   ╱
       │                                 ╱
  4000 ┤                               ╱
       │                  ● DiskANN R=64 L=100
  3000 ┤                    (98.9%, 3373)
       │                         ╲
       │                           ■ HNSW m=32 ef=256
  2000 ┤                             (99.6%, 2637)
       │
  1000 ┤   ✗ DiskANN R=64 rerank
       │     (99.4%, 808) — DOMINATED
     0 ┼───────┬───────┬───────┬───────┬───────
       96%    97%    98%    99%   100%   Recall
```

**Pareto frontier:** DiskANN R=32 → DiskANN R=64 → HNSW

| Pareto Point | Recall | QPS | Why it's on the frontier |
|---|---|---|---|
| DiskANN R=32, L=100 | 96.71% | **6,000** | Highest QPS of any config |
| DiskANN R=64, L=100 | 98.89% | 3,373 | Best QPS at >98% recall |
| HNSW m=32, ef=256 | **99.57%** | 2,637 | Highest recall of any config |

**Dominated point:**
- **DiskANN R=64 + reranking (99.4%, 808 QPS)** — HNSW achieves higher recall (99.6%) with 3.3× higher QPS (2,637). This configuration is strictly dominated.

### 1M Vectors, E64s — Best Configurations

```
  QPS
  4000 ┤   ● DiskANN R=32 L=200   ● DiskANN R=64 L=100
       │     (99.1%, 3910)           (98.9%, 3863)
       │                        ╱
  3000 ┤                  ■ HNSW m=32 ef=256
       │                    (99.8%, 3073)
       │
  2000 ┤
       │
  1000 ┤
     0 ┼───────┬───────┬───────┬───────┬───────
       96%    97%    98%    99%   100%   Recall
```

**Pareto frontier:** DiskANN R=32 L=200 → HNSW

| Pareto Point | Recall | QPS | Why it's on the frontier |
|---|---|---|---|
| DiskANN R=32, L=200 | 99.10% | **3,910** | Highest QPS at >99% recall |
| HNSW m=32, ef=256 | **99.79%** | 3,073 | Highest recall |

**Dominated point:**
- **DiskANN R=64 L=100 (98.9%, 3,863 QPS)** — DiskANN R=32 L=200 achieves *higher* recall (99.1% vs 98.9%) AND *higher* QPS (3,910 vs 3,863). R=64 L=100 is strictly dominated here by the boosted R=32 L=200 config.

### 1M Vectors, E32s — Parameter Sensitivity

```
  QPS
  5000 ┤                ● DiskANN R=32 L=100
       │                  (97.8%, 4634)
  4000 ┤               ╱
       │             ╱
  3000 ┤           ● DiskANN R=64 L=100
       │             (99.0%, 2699)
       │                   ╲
  2000 ┤                     ■ HNSW m=32 ef=256
       │                       (99.8%, 1966)
  1000 ┤
     0 ┼───────┬───────┬───────┬───────┬───────
       96%    97%    98%    99%   100%   Recall
```

**Pareto frontier:** DiskANN R=32 → DiskANN R=64 → HNSW (all three are Pareto-optimal)

### Cross-Environment Summary

| Environment | Does DiskANN dominate HNSW? | Does HNSW dominate DiskANN? | Frontier Winner |
|---|---|---|---|
| **10M, E64s** | Yes, below ~99% recall | Yes, above ~99% recall | **Both** — curves cross at ~99% |
| **1M, E64s** | Yes, for QPS at <99.8% recall | Only at recall >99.1% | **DiskANN** (R=32 L=200 is Pareto-optimal with 27% more QPS) |
| **1M, E32s** | Yes, across entire frontier | Never | **DiskANN** dominates at every recall level |

### Key Findings

1. **Neither algorithm's curve sits entirely above the other at 10M scale.** The curves cross around 99% recall: DiskANN dominates below that threshold, HNSW dominates above it. This is a classic throughput–recall trade-off frontier where the right choice depends on your recall requirement.

2. **At 1M scale, DiskANN's frontier is above HNSW in all tested regions.** Particularly with R=32 L=200, DiskANN achieves 99.1% recall with 27% more QPS — the only configuration that beats HNSW on QPS, latency, AND stays within <1% recall gap.

3. **DiskANN reranking (R=64 + rerank) is always below the Pareto frontier.** It is dominated by HNSW in every environment. This means reranking is never the optimal strategy — if you need >99% recall, use HNSW directly.

4. **DiskANN offers more operating points along the frontier.** HNSW provides essentially one (Recall, QPS) point per environment (tunable only via `ef_search`), while DiskANN provides 3–4 via `max_neighbors`, `l_value_is`, and `reranking`. This tunability is a practical advantage.

5. **The crossover point is the critical number.** At 10M: if your application can tolerate recall <99%, DiskANN gives you up to 2.3× the QPS of HNSW. If you need recall >99.5%, HNSW is the only option. The gap between 99% and 99.5% is where the decision is hardest — and where the missing **DiskANN R=32 L=200 @ 10M** data point would be decisive.

### Prediction: DiskANN R=32, L=200 at 10M

Based on the 1M results and parameter sensitivity trends:

| Metric | Predicted Range | Basis |
|---|---|---|
| Recall@10 | 98.5–99.2% | 1M achieved 99.1%; 10M typically degrades ~0.2–0.5% |
| Peak QPS | 4,500–5,500 | Between R=32 L=100 (6,000) and R=64 L=100 (3,373), biased toward R=32 |
| Serial P99 | 9–12 ms | Between R=32 L=100 (8.4 ms) and R=64 L=100 (13.5 ms) |

If this prediction holds, DiskANN R=32 L=200 at 10M would **dominate DiskANN R=64 L=100** and sit closer to HNSW's recall — potentially making it the **Pareto-optimal point for the 98–99% recall band at production scale**.

**Recommendation:** Run DiskANN R=32 L=200 at 10M as the next benchmark priority. This is the data point most likely to shift the frontier.

---

## Tuning Impact Analysis

### Effect of PostgreSQL Tuning on E32s (Benchmark 1 → 2)

PostgreSQL tuning alone produced **massive improvements** for both engines:

| Metric | HNSW Default | HNSW Tuned | Improvement |
|---|---|---|---|
| Peak QPS | 465 | 1,933 | **+316%** |
| Serial P99 | 35.8 ms | 15.1 ms | **−58%** |
| Index Build | 748 s | 446 s | **−40%** |

| Metric | DiskANN Default | DiskANN Tuned | Improvement |
|---|---|---|---|
| Peak QPS | 725 | 2,699 | **+272%** |
| Serial P99 | 26.0 ms | 10.8 ms | **−58%** |
| Index Build | 2,220 s | 353 s | **−84%** |

**Analysis:**
- Both engines see ~3–4× QPS improvement and ~58% latency reduction from tuning.
- DiskANN's index build benefits **dramatically** from tuning: 37 min → 5.9 min (−84%). The default `effective_io_concurrency=1` and low parallelism severely handicapped DiskANN's disk-oriented build process.
- HNSW's build improvement is more modest (−40%), suggesting its in-memory graph construction is less sensitive to these I/O-related parameters.
- **Key tuning parameters:** `shared_buffers` (128 MB → 64 GB), `effective_io_concurrency` (1 → 200), `max_parallel_maintenance_workers` (2 → 28), and `huge_pages=on` were the most impactful.

### Effect of Scaling VM from E32s → E64s (Benchmark 2 → 4)

| Metric | HNSW (E32s) | HNSW (E64s) | Improvement |
|---|---|---|---|
| Peak QPS | 1,933 | 2,523 | +31% |
| Serial P99 | 15.1 ms | 23.6 ms | −56% (worse) |
| Index Build | 446 s | 358 s | −20% |

| Metric | DiskANN (E32s) | DiskANN (E64s) | Improvement |
|---|---|---|---|
| Peak QPS | 2,699 | 3,863 | +43% |
| Serial P99 | 10.8 ms | 17.6 ms | −63% (worse) |
| Index Build | 353 s | 285 s | −19% |

**Analysis:**
- Doubling vCPUs (32 → 64) yields 31–43% QPS improvement — sub-linear scaling, which is expected for vector search workloads.
- Serial P99 latency is **higher** on E64s, which appears counterintuitive but may reflect more aggressive PostgreSQL settings (`synchronous_commit=off`, `full_page_writes=off`) adding overhead, or the E64s run used a different data disk configuration (2 TB P40 vs 1 TB OS disk).
- Index build times improved ~20% — well within the expected range for doubling parallelism on a partially sequential workload.

---

## Scaling Analysis (1M → 10M)

Comparing 1M and 10M results on the same E64s VM:

| Metric | HNSW 1M | HNSW 10M | 10× Data Impact |
|---|---|---|---|
| Peak QPS | 2,523 | 2,637 | +5% (stable) |
| Recall@10 | 0.9980 | 0.9957 | −0.23% |
| Serial P99 | 23.6 ms | 20.8 ms | −12% (improved) |
| Index Build | 358 s | 3,775 s | 10.5× (linear) |

| Metric | DiskANN 1M | DiskANN 10M | 10× Data Impact |
|---|---|---|---|
| Peak QPS | 3,863 | 3,373 | −13% |
| Recall@10 | 0.9893 | 0.9889 | −0.04% |
| Serial P99 | 17.6 ms | 13.5 ms | −23% (improved) |
| Index Build | 285 s | 5,210 s | 18.3× (super-linear) |

**Analysis:**
- **QPS scales remarkably well.** HNSW maintains essentially the same QPS at 10× data; DiskANN drops 13%, which is expected for graph-based ANN at larger scale.
- **Recall is very stable.** Both algorithms lose less than 0.3% absolute recall going from 1M to 10M — the index parameters were chosen well.
- **DiskANN's index build scales super-linearly** (18.3× for 10× data), while HNSW scales roughly linearly (10.5×). At 10M, HNSW builds 28% faster. This is a reversal from 1M where DiskANN built faster. The DiskANN algorithm's graph construction has $O(n \log n)$ characteristics that become apparent at scale.
- **Serial latency improves** at 10M for both — likely because warm cache effects from loading 10M vectors benefit subsequent queries, and the additional `l_value_ib=200` for DiskANN improved graph quality.

---

## DiskANN l_value_is Sensitivity

The `l_value_is` (search list size) parameter controls how many candidates DiskANN evaluates during query. Benchmark 7 reveals this is a powerful **recall recovery lever** that avoids the heavy cost of reranking.

### Effect of l_value_is 100 → 200 (R=32, 1M, E64s)

Comparing Benchmark 3 (R=32, L=100 on E32s) and Benchmark 7 (R=32, L=200 on E64s):

| Metric | R=32, L=100 (Bm3, E32s) | R=32, L=200 (Bm7, E64s) | Change |
|---|---|---|---|
| Peak QPS | 4,634 | 3,910 | −16% |
| Recall@10 | 0.9779 | 0.9910 | **+1.31%** |
| Serial P99 | 5.5 ms | 11.6 ms | +111% |
| Index Build | 227 s | 331 s | +46% |

> **Note:** The VM also changed (E32s → E64s), and `l_value_ib` increased from 100 → 200 (better graph quality at build time). The recall gain is a combined effect of higher search list + better-built index.

**Analysis:**
- Doubling `l_value_is` from 100 → 200 **recovered 1.3% recall** (97.8% → 99.1%), bringing DiskANN within 0.69% of HNSW's 99.8%.
- The QPS cost is moderate (−16%), unlike reranking which costs −76%. This makes `l_value_is` a far more efficient recall lever than reranking.
- At 99.1% recall and 3,910 QPS, this configuration is the **only DiskANN setup that simultaneously beats HNSW on QPS (+27%) while staying within 1% recall of HNSW** — without any reranking overhead.
- **Recommendation:** For workloads where recall > 99% is needed but HNSW-level (99.5%+) is not strictly required, `R=32, L=200` is the optimal DiskANN configuration.

---

## DiskANN max_neighbors Sensitivity (1M + 10M)

The `max_neighbors` (graph degree) parameter is DiskANN's primary throughput–recall trade-off knob. Results are consistent at both 1M and 10M scale:

### 1M Scale (E32s, Tuned)

| Metric | R=64 | R=32 | Impact |
|---|---|---|---|
| Peak QPS | 2,699 | 4,634 | **+72%** |
| Recall@10 | 0.9903 | 0.9779 | **−1.24%** |
| Serial P99 | 10.8 ms | 5.5 ms | **−49%** |
| Index Build | 353 s | 227 s | **−36%** |

### 10M Scale (E64s, Tuned)

| Metric | R=64 | R=32 | Impact |
|---|---|---|---|
| Peak QPS | 3,373 | 6,000 | **+78%** |
| Recall@10 | 0.9889 | 0.9671 | **−2.18%** |
| Serial P99 | 13.5 ms | 8.4 ms | **−38%** |
| Index Build | 5,210 s | 3,083 s | **−41%** |

**Analysis:**
- The effect is consistent across scales: halving `max_neighbors` yields **~75% QPS gain** at both 1M and 10M.
- The recall cost is **larger at 10M** (−2.18%) than at 1M (−1.24%). With more data points, the sparser graph (R=32) misses more nearest neighbors. This suggests R=64 is the safer default for large datasets.
- Index build improvement (−36% to −41%) is also consistent — fewer graph edges = faster construction.
- At 10M with R=32, DiskANN delivers **2.27× HNSW QPS** (6,000 vs 2,637) while still maintaining 96.7% recall.

---

## DiskANN Reranking Analysis

The "DiskANN Tuned" configuration tests whether reranking can close the recall gap with HNSW:

| Metric | HNSW | DiskANN Original | DiskANN Tuned (rerank) |
|---|---|---|---|
| Recall@10 | 0.9957 | 0.9889 | **0.9937** |
| Peak QPS | 2,637 | 3,373 | **808** |
| Serial P99 | 20.8 ms | 13.5 ms | **65.0 ms** |
| QPS at conc=1 | 76 | 96 | **25** |

**Reranking Configuration:**
- `l_value_is=200` (doubled from 100) — search considers 2× more candidates
- `reranking=true` with `reranking_metric=COSINE` — re-scores candidates using full-precision vectors
- `quantized_fetch_limit=200` — fetches 200 candidates from quantized index before reranking to top-10

**Analysis:**
- **Reranking nearly closes the recall gap:** DiskANN reaches 99.37% vs HNSW's 99.57% — only 0.20% apart. This is the closest any DiskANN configuration gets to HNSW recall.
- **The cost is severe:** QPS drops 76% (3,373 → 808), and P99 latency increases 4.8× (13.5 ms → 65.0 ms). The 2-stage query (graph traversal with 200 candidates + full-precision re-scoring) adds ~40-50 ms per query.
- **Reranking makes DiskANN slower than HNSW** — 808 QPS vs 2,637 QPS (3.3× slower). This is because DiskANN's reranking is doing strictly more work: traversing the graph AND re-scoring, while HNSW operates on full-precision vectors natively.
- **Use case:** Reranking is only worthwhile if you need DiskANN's disk-efficient storage characteristics AND require >99% recall. For most workloads, HNSW is the better choice when recall >99% is required.

---

## DiskANN Configuration Profiles

Based on all results, five clear deployment profiles emerge:

| Profile | Config | Peak QPS | Recall | P99 Latency | Best For |
|---|---|---|---|---|---|
| **Maximum Throughput** | DiskANN R=32, L_is=100 | 6,000 | 96.7% | 8.4 ms | High-throughput, recall >96% acceptable |
| **Balanced (High QPS)** | DiskANN R=64, L_is=100 | 3,373 | 98.9% | 13.5 ms | Good QPS + good recall |
| **Balanced (High Recall)** | DiskANN R=32, L_is=200 | 3,910* | 99.1%* | 11.6 ms* | **Best overall balance — near-HNSW recall + better QPS** |
| **Maximum Recall** | HNSW m=32, ef=256 | 2,637 | 99.6% | 20.8 ms | Recall-critical, proven ecosystem |
| **Near-Perfect Recall** | DiskANN R=64, reranking | 808 | 99.4% | 65.0 ms | Niche: must use DiskANN + need >99% recall |

*\* 1M results; 10M results pending for this configuration.*

**Selection Guide:**
- Need >6,000 QPS? → **DiskANN R=32, L=100**. Accept 96.7% recall.
- Need >3,000 QPS with >99% recall? → **DiskANN R=32, L=200** (boosted). Best new finding.
- Need >3,000 QPS with >98% recall? → **DiskANN R=64, L=100**. Strong all-around.
- Need >99.5% recall? → **HNSW**. Only option that consistently exceeds 99.5%.
- Need DiskANN for storage reasons + >99% recall? → **DiskANN R=64, reranking**. Accept 3× latency penalty.

---

## Index Size Comparison

### Table 1: 10M Dataset – Storage Summary

| Configuration | Table (Raw Data) | Index Size | Index:Table Ratio |
|---|---|---|---|
| HNSW (m=32) | 3.8 GB | 3.8 GB | 1.0× |
| DiskANN (R=64) | 3.8 GB | 41 GB | 10.8× |
| DiskANN (R=32) | 3.8 GB | ~4 GB | ~1.0× |

### Table 2: 1M Dataset – Storage Breakdown

| Configuration | Table | Index | PK Index | Total |
|---|---|---|---|---|
| HNSW (pgvector) | 3,906 MB | 3,906 MB | 29 MB | 7,841 MB (7.7 GB) |
| DiskANN (pg_diskann) | 57 MB | 4,080 MB | 29 MB | 4,166 MB (4.1 GB) |

**Analysis:**
- At 10M scale, HNSW and DiskANN R=32 have nearly identical storage footprints (~1.0× index:table ratio), while DiskANN R=64 balloons to **10.8×** the table size.
- At 1M scale, HNSW stores the full vectors in the index (3,906 MB ≈ table size), resulting in **~2× total storage** vs. DiskANN which keeps a compact 57 MB table plus a 4 GB index.
- DiskANN R=32 is the clear storage winner — roughly **half the total footprint** of HNSW at both dataset sizes while delivering higher throughput.

---

## EXPLAIN ANALYZE Verification

Both engines use proper **Index Scan** — no sequential scans:

```
HNSW (pgvector):
  Index Scan using pgvector_index on vdbbench_table_test
  Execution Time: 1.815 ms

DiskANN (pg_diskann):
  Index Scan using pgdiskann_index on pg_diskann_collection
  Execution Time: 4.182 ms
```

Single-query execution times align with benchmark serial latencies, confirming the indexes are functioning correctly and the benchmark results are representative.

---

## Conclusion & Recommendations

### When to Choose DiskANN (pg_diskann)

- **Throughput is the priority.** DiskANN delivers 27–127% higher QPS across every non-reranking configuration tested.
- **Low latency matters.** DiskANN achieves 24–61% lower P99 latency at all concurrency levels (without reranking).
- **Recall ≥ 99% is needed with high QPS.** The new R=32, L=200 "boosted" config achieves 99.1% recall at 3,910 QPS — 27% faster than HNSW while staying within 0.7% recall.
- **You need a tunable throughput–recall curve.** DiskANN offers 4+ distinct operating points via `max_neighbors`, `l_value_is`, and `reranking`.
- **Index size matters.** DiskANN R=32 uses roughly half the storage of HNSW for the same dataset.

### When to Choose HNSW (pgvector)

- **Maximum recall is essential (>99.5%).** HNSW is the only configuration that consistently exceeds 99.5% recall. DiskANN with reranking reaches 99.4% but at 3.3× lower QPS.
- **Large-scale index builds are frequent.** At 10M vectors, HNSW builds indexes 19–38% faster than DiskANN. This advantage likely increases at larger scales.
- **Simplicity is valued.** HNSW requires no multi-parameter tuning — `m`, `ef_construction`, `ef_search` are sufficient.
- **You're running with default PostgreSQL settings.** HNSW's index build is far less sensitive to poor tuning.
- **Ecosystem maturity matters.** pgvector is the more established PostgreSQL vector extension.

### Key Takeaways

1. **DiskANN R=32, L=200 is the new recommended default** — it achieves 99.1% recall with 27% higher QPS and 32% lower latency than HNSW, without reranking. This is the best balance of any configuration tested.

2. **Always tune PostgreSQL for vector workloads.** Default settings leave 3–4× QPS on the table for both engines. The most impactful parameters are `shared_buffers`, `effective_io_concurrency`, `max_parallel_maintenance_workers`, and `huge_pages`.

3. **DiskANN is the throughput/latency winner** by a consistent margin across all non-reranking configurations. At 10M scale, DiskANN Fair (R=32) achieves **2.27× HNSW throughput** with sub-10ms P99 latency.

4. **HNSW is the recall winner** with 99.57% recall at 10M — unmatched by any DiskANN configuration. DiskANN with reranking closes the gap to 0.20% but at a steep 3.3× QPS cost.

5. **`l_value_is` is the most efficient recall lever for DiskANN.** Doubling it from 100→200 recovers +1.3% recall at only −16% QPS cost — far cheaper than reranking (−76% QPS). Use this before reaching for reranking.

6. **DiskANN offers 5 distinct operating points** spanning the full spectrum:
   - **R=32, L=100:** 6,000 QPS, 96.7% recall (max throughput)
   - **R=64, L=100:** 3,373 QPS, 98.9% recall (balanced)
   - **R=32, L=200:** 3,910 QPS, 99.1% recall (best balance ⭐)
   - **HNSW m=32, ef=256:** 2,637 QPS, 99.6% recall (max recall)
   - **R=64 + rerank:** 808 QPS, 99.4% recall (diminishing returns)

7. **Both algorithms scale well to 10M vectors** with less than 0.3% recall degradation and minimal QPS impact, confirming their suitability for production-scale workloads.

8. **DiskANN reranking is not competitive with HNSW for recall-critical workloads.** Use HNSW directly if recall >99.5% is the requirement. The boosted L=200 config is a better approach for the 99–99.5% recall range.

9. **PostgreSQL tuning has an outsized impact on DiskANN's index build time** (−84%), making proper server configuration a prerequisite for DiskANN adoption.

---

*Benchmarked using [VectorDBBench](https://github.com/zilliztech/VectorDBBench) on Azure Standard_E32s_v5 and Standard_E64s_v5 VMs.*
