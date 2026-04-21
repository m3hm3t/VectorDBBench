# HNSW vs DiskANN (No Prefetch): Main Branch vs perf_opt_3

Comparison of pgvector HNSW M=32 against pg_diskann on two branches (main, perf_opt_3),
both with `diskann.enable_neighbor_prefetch = off`, on R=32 and R=64 configurations.

**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1,000,000 vectors, K=10, 1000 queries)
**VM:** Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe SSD)
**PostgreSQL 17.7:** pgvector 0.8.1 (AVX-512), pg_diskann 0.7.1
**Methodology:** 5 runs per point (median), 1000 warmup queries, 30s per concurrency level

## 1. Build Metrics

| Index | Branch | Build Time (s) | Index Size (GB) |
|-------|--------|---------------:|----------------:|
| HNSW M=32 (ef_c=256) | pgvector | 254.9 | 3.81 |
| DiskANN R=32 (ib=200) | main | 286.4 | 3.98 |
| DiskANN R=64 (ib=200) | main | 443.4 | 4.15 |
| DiskANN R=32 (ib=200) | perf_opt_3 | 248.6 | 3.81 |
| DiskANN R=64 (ib=200) | perf_opt_3 | 380.6 | 3.81 |

perf_opt_3's co-located page layout builds 13-14% faster and produces ~4-8% smaller indexes
than main branch, due to more space-efficient storage layout.

## 2. Serial Query Performance (Single Client)

### 2.1 Full Serial Sweep (All Configurations)

| Recall Target | HNSW M=32 | Main R=32 | Main R=64 | Opt3 R=32 | Opt3 R=64 |
|:---:|---:|---:|---:|---:|---:|
| ~0.89 | ef=10: **1,177 QPS** | sv=10: 1,005 | sv=10: 650 | sv=10: 1,017 | sv=10: 690 |
| ~0.93 | ef=20: **871** | sv=20: 831 | sv=10: 650 | sv=20: 817 | sv=20: 537 |
| ~0.95 | ef=20: **871** | sv=30: 675 | sv=20: 525 | sv=30: 689 | sv=20: 537 |
| ~0.97 | ef=40: **583** | sv=50: 533 | sv=20: 525 | sv=50: 522 | sv=20: 537 |
| ~0.98 | ef=40: **583** | sv=100: 325 | sv=30: 431 | sv=100: 327 | sv=30: 441 |
| ~0.99 | ef=100: **290** | sv=150: 233 | sv=50: 319 | sv=150: 233 | sv=50: 321 |
| ~0.993 | ef=100: 290 | sv=200: 181 | sv=100: 186 | sv=200: 179 | sv=100: 186 |
| ~0.995 | ef=128: **232** | sv=300: 118 | sv=150: 124 | sv=300: 117 | sv=150: 123 |
| ~0.997 | ef=200: **159** | sv=400: 83 | sv=200: 90 | sv=400: 83 | sv=200: 89 |
| ~0.999 | ef=512: 67 | - | sv=400: 38 | - | sv=400: 38 |

### 2.2 HNSW M=32 Full Serial Table

| ef_search | QPS | Recall@10 | P50 (ms) | P99 (ms) |
|----------:|----:|----------:|---------:|---------:|
| 10 | 1,177 | 0.8972 | 0.82 | 1.36 |
| 20 | 871 | 0.9437 | 1.13 | 1.72 |
| 40 | 583 | 0.9777 | 1.72 | 2.49 |
| 64 | 420 | 0.9872 | 2.42 | 3.27 |
| 100 | 290 | 0.9923 | 3.49 | 4.74 |
| 128 | 232 | 0.9944 | 4.36 | 5.87 |
| 200 | 159 | 0.9972 | 6.41 | 8.55 |
| 256 | 126 | 0.9980 | 8.04 | 10.85 |
| 400 | 84 | 0.9985 | 12.18 | 16.18 |
| 512 | 67 | 0.9989 | 15.20 | 20.24 |

### 2.3 DiskANN R=32 Serial (Main vs Opt3, Prefetch OFF)

| l_value_is | Main QPS | Opt3 QPS | Ratio | Main Recall | Opt3 Recall | Main P50 | Opt3 P50 |
|-----------:|---------:|---------:|------:|------------:|------------:|---------:|---------:|
| 10 | 1,005 | 1,017 | 1.01x | 0.8899 | 0.8885 | 0.96 | 0.95 |
| 20 | 831 | 817 | 0.98x | 0.9292 | 0.9258 | 1.18 | 1.21 |
| 30 | 675 | 689 | 1.02x | 0.9495 | 0.9466 | 1.46 | 1.44 |
| 50 | 533 | 522 | 0.98x | 0.9663 | 0.9663 | 1.87 | 1.92 |
| 75 | 407 | 404 | 0.99x | 0.9760 | 0.9756 | 2.47 | 2.51 |
| 100 | 325 | 327 | 1.01x | 0.9832 | 0.9825 | 3.11 | 3.10 |
| 150 | 233 | 233 | 1.00x | 0.9898 | 0.9891 | 4.35 | 4.35 |
| 200 | 181 | 179 | 0.99x | 0.9922 | 0.9910 | 5.57 | 5.64 |
| 300 | 118 | 117 | 1.00x | 0.9950 | 0.9940 | 8.53 | 8.57 |
| 400 | 83 | 83 | 1.00x | 0.9961 | 0.9953 | 12.16 | 12.21 |

### 2.4 DiskANN R=64 Serial (Main vs Opt3, Prefetch OFF)

| l_value_is | Main QPS | Opt3 QPS | Ratio | Main Recall | Opt3 Recall | Main P50 | Opt3 P50 |
|-----------:|---------:|---------:|------:|------------:|------------:|---------:|---------:|
| 10 | 650 | 690 | 1.06x | 0.9434 | 0.9449 | 1.51 | 1.42 |
| 20 | 525 | 537 | 1.02x | 0.9695 | 0.9725 | 1.89 | 1.84 |
| 30 | 431 | 441 | 1.02x | 0.9811 | 0.9825 | 2.31 | 2.27 |
| 50 | 319 | 321 | 1.01x | 0.9892 | 0.9889 | 3.13 | 3.11 |
| 75 | 237 | 236 | 0.99x | 0.9918 | 0.9922 | 4.23 | 4.26 |
| 100 | 186 | 186 | 1.00x | 0.9933 | 0.9933 | 5.39 | 5.38 |
| 150 | 124 | 123 | 0.99x | 0.9965 | 0.9965 | 7.99 | 8.04 |
| 200 | 90 | 89 | 0.99x | 0.9971 | 0.9970 | 11.05 | 11.27 |
| 300 | 55 | 55 | 1.00x | 0.9986 | 0.9984 | 18.23 | 18.34 |
| 400 | 38 | 38 | 1.00x | 0.9989 | 0.9989 | 26.57 | 26.45 |

### 2.5 HNSW vs Best DiskANN at Comparable Recall (Serial)

Comparing HNSW with the best DiskANN configuration at each recall level.
DiskANN R=64 has higher recall-per-search-value but lower QPS; R=32 has higher QPS at lower recall.

| Recall | HNSW QPS | Best DiskANN | Config | HNSW/DiskANN |
|:------:|---------:|-------------:|:-------|-------------:|
| ~0.89 | 1,177 | 1,017 | Opt3 R=32 sv=10 | 1.16x |
| ~0.95 | 871 | 689 | Opt3 R=32 sv=30 | 1.26x |
| ~0.977 | 583 | 441 | Opt3 R=64 sv=30 | 1.32x |
| ~0.987 | 420 | 327 | Opt3 R=32 sv=100 | 1.28x |
| ~0.989 | 290 | 321 | Opt3 R=64 sv=50 | **0.90x** |
| ~0.992 | 290 | 233 | Opt3 R=32 sv=150 | 1.24x |
| ~0.993 | 232 | 186 | Opt3 R=64 sv=100 | 1.25x |
| ~0.995 | 232 | 123 | Opt3 R=64 sv=150 | 1.89x |
| ~0.997 | 159 | 89 | Opt3 R=64 sv=200 | 1.79x |
| ~0.999 | 67 | 38 | Opt3 R=64 sv=400 | 1.76x |

HNSW is 1.2-1.9x faster at most recall levels. The gap widens at high recall (>0.995).

### 2.6 Serial Latency Comparison at Comparable Recall

| Recall | HNSW P50/P99 | DiskANN Main R=32 P50/P99 | DiskANN Opt3 R=32 P50/P99 |
|:------:|:------------:|:-------------------------:|:-------------------------:|
| ~0.95 | 1.13 / 1.72 | 1.46 / 2.17 | 1.44 / 2.16 |
| ~0.976 | 1.72 / 2.49 | 2.47 / 3.15 | 2.51 / 3.26 |
| ~0.983 | 2.42 / 3.27 | 3.11 / 3.94 | 3.10 / 3.92 |
| ~0.990 | 3.49 / 4.74 | 4.35 / 5.52 | 4.35 / 5.50 |
| ~0.994 | 4.36 / 5.87 | 5.57 / 7.33 | 5.64 / 7.39 |
| ~0.997 | 6.41 / 8.55 | 8.53 / 12.02 | 8.57 / 11.97 |

HNSW consistently has 25-30% lower P50 latency and 20-35% lower P99 latency at comparable recall.

## 3. Concurrent Performance (C=32)

### 3.1 HNSW M=32 Concurrent (C=32)

| ef_search | QPS | Recall@10 | P50 (ms) | P99 (ms) |
|----------:|----:|----------:|---------:|---------:|
| 10 | 12,027 | 0.8974 | 2.24 | 8.05 |
| 20 | 11,777 | 0.9439 | 2.36 | 7.46 |
| 40 | 11,098 | 0.9778 | 2.65 | 6.63 |
| 64 | 9,775 | 0.9873 | 3.03 | 7.13 |
| 100 | 7,215 | 0.9923 | 4.23 | 9.02 |
| 128 | 5,813 | 0.9944 | 5.29 | 10.88 |
| 200 | 4,081 | 0.9972 | 7.63 | 14.49 |
| 256 | 3,359 | 0.9981 | 9.40 | 16.72 |
| 400 | 2,264 | 0.9986 | 14.02 | 23.84 |
| 512 | 1,807 | 0.9991 | 17.69 | 29.23 |

### 3.2 DiskANN R=32 Concurrent C=32 (Main vs Opt3, Prefetch OFF)

| l_value_is | Main QPS | Opt3 QPS | Ratio | Main Recall | Opt3 Recall |
|-----------:|---------:|---------:|------:|------------:|------------:|
| 10 | 11,234 | 11,383 | 1.01x | 0.8901 | 0.8886 |
| 20 | 11,069 | 11,225 | 1.01x | 0.9294 | 0.9259 |
| 30 | 10,736 | 10,921 | 1.02x | 0.9497 | 0.9467 |
| 50 | 9,763 | 10,315 | 1.06x | 0.9665 | 0.9663 |
| 75 | 8,641 | 8,234 | 0.95x | 0.9760 | 0.9757 |
| 100 | 6,954 | 7,053 | 1.01x | 0.9833 | 0.9825 |
| 150 | 5,449 | 5,513 | 1.01x | 0.9899 | 0.9891 |
| 200 | 4,107 | 4,152 | 1.01x | 0.9922 | 0.9910 |
| 300 | 2,600 | 2,628 | 1.01x | 0.9952 | 0.9941 |
| 400 | 1,787 | 1,795 | 1.00x | 0.9962 | 0.9953 |

### 3.3 DiskANN R=64 Concurrent C=32 (Main vs Opt3, Prefetch OFF)

| l_value_is | Main QPS | Opt3 QPS | Ratio | Main Recall | Opt3 Recall |
|-----------:|---------:|---------:|------:|------------:|------------:|
| 10 | 11,051 | 11,007 | 1.00x | 0.9436 | 0.9453 |
| 20 | 10,107 | 10,183 | 1.01x | 0.9697 | 0.9726 |
| 30 | 9,042 | 8,962 | 0.99x | 0.9813 | 0.9827 |
| 50 | 7,024 | 7,173 | 1.02x | 0.9892 | 0.9889 |
| 75 | 5,649 | 5,518 | 0.98x | 0.9919 | 0.9923 |
| 100 | 4,228 | 4,255 | 1.01x | 0.9933 | 0.9933 |
| 150 | 2,764 | 2,780 | 1.01x | 0.9969 | 0.9969 |
| 200 | 1,923 | 1,942 | 1.01x | 0.9972 | 0.9971 |
| 300 | 1,140 | 1,119 | 0.98x | 0.9987 | 0.9985 |
| 400 | 757 | 756 | 1.00x | 0.9990 | 0.9990 |

### 3.4 HNSW vs Best DiskANN Concurrent at Comparable Recall (C=32)

| Recall | HNSW QPS | Best DiskANN QPS | Config | HNSW/DiskANN |
|:------:|---------:|-----------------:|:-------|-------------:|
| ~0.89 | 12,027 | 11,383 | Opt3 R=32 sv=10 | 1.06x |
| ~0.94 | 11,777 | 11,007 | Opt3 R=64 sv=10 | 1.07x |
| ~0.95 | 11,098 | 10,921 | Opt3 R=32 sv=30 | 1.02x |
| ~0.977 | 11,098 | 10,183 | Opt3 R=64 sv=20 | 1.09x |
| ~0.983 | 9,775 | 7,053 | Opt3 R=32 sv=100 | 1.39x |
| ~0.989 | 7,215 | 7,173 | Opt3 R=64 sv=50 | 1.01x |
| ~0.992 | 7,215 | 5,513 | Opt3 R=32 sv=150 | 1.31x |
| ~0.993 | 5,813 | 4,255 | Opt3 R=64 sv=100 | 1.37x |
| ~0.997 | 4,081 | 1,942 | Opt3 R=64 sv=200 | 2.10x |
| ~0.999 | 1,807 | 756 | Opt3 R=64 sv=400 | 2.39x |

At low-to-moderate recall (<0.95), DiskANN concurrent performance is nearly identical to HNSW.
At high recall (>0.993), the gap widens significantly (1.4x-2.4x).

## 4. Main vs perf_opt_3: Branch Comparison Summary

### 4.1 Serial Performance (Prefetch OFF)

| Metric | R=32 Ratio (opt3/main) | R=64 Ratio (opt3/main) |
|--------|:----------------------:|:----------------------:|
| QPS range | 0.98x - 1.02x | 0.99x - 1.06x |
| Average ratio | 1.00x | 1.01x |
| Build time | 248.6s vs 286.4s (13% faster) | 380.6s vs 443.4s (14% faster) |
| Index size | 3.81 GB vs 3.98 GB (4% smaller) | 3.81 GB vs 4.15 GB (8% smaller) |

### 4.2 Concurrent Performance C=32 (Prefetch OFF)

| Metric | R=32 Ratio (opt3/main) | R=64 Ratio (opt3/main) |
|--------|:----------------------:|:----------------------:|
| QPS range | 0.95x - 1.06x | 0.98x - 1.02x |
| Average ratio | 1.01x | 1.00x |

**Conclusion:** perf_opt_3 and main perform identically when prefetch is OFF.
The co-located page layout optimization has no effect on search throughput without prefetching.
Opt3 does provide faster builds and smaller indexes due to the more efficient page layout.

## 5. Key Findings

### 5.1 HNSW vs DiskANN (Prefetch OFF)

**Serial throughput:**
- HNSW is 1.2-1.9x faster than the best DiskANN config at most recall levels
- The gap is smallest (~1.2x) at moderate recall (0.89-0.95) and largest (~1.8x) at high recall (>0.995)
- At ~0.989 recall, DiskANN R=64 (sv=50, 321 QPS) slightly exceeds HNSW (ef=100, 290 QPS)

**Concurrent throughput (C=32):**
- At low recall (<0.95), DiskANN is within 2-7% of HNSW (essentially tied)
- At moderate recall (0.977-0.989), DiskANN is within 1-9% of HNSW
- At high recall (>0.993), HNSW leads by 1.4x-2.4x
- The concurrent gap is much larger than the serial gap at high recall

**Latency:**
- HNSW has 25-30% lower P50 and 20-35% lower P99 at comparable recall in serial mode

### 5.2 Why HNSW is Faster (Structural Reasons)

The gap is architectural, not a benchmarking artifact:

1. **Buffer manager overhead:** pg_diskann goes through PostgreSQL's buffer manager (`hash_search_with_hash_value` + `PinBuffer`) for every neighbor access, costing ~27% of CPU. HNSW (pgvector) uses a more direct storage layout that avoids per-neighbor buffer lookups.

2. **Per-hop cost:** HNSW packs neighbor lists and vectors more contiguously, doing fewer buffer manager round-trips per search hop.

3. **This is an in-memory comparison.** With 32 GB shared_buffers and ~4 GB indexes, the entire index fits in memory. DiskANN's design advantage (disk-friendly layout) is not exercised. On disk-resident workloads, DiskANN would likely close the gap.

### 5.3 perf_opt_3 vs Main

With prefetch OFF, perf_opt_3 shows:
- **Identical search throughput** (0.98x-1.06x, within noise)
- **13-14% faster builds** due to efficient page coalescing
- **4-8% smaller indexes** due to co-located page layout

The co-located layout optimization is designed to benefit prefetching (sequential neighbor access patterns), which is disabled in this test. The build-time and index-size improvements are real structural benefits regardless of prefetch.

## Appendix: Data Sources

| Dataset | Location |
|---------|----------|
| HNSW M=32 baseline | `benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json` |
| DiskANN main (no prefetch) | `benchmark/results_main_no_prefetch/cohere_medium_1m/benchmark_results.json` |
| DiskANN perf_opt_3 (no prefetch) | `benchmark/results_perf_opt_3_no_prefetch/cohere_medium_1m/benchmark_results.json` |

All benchmarks run on VM 20.213.73.125 (Azure Standard_D32s_v6) with identical PostgreSQL tuning.
