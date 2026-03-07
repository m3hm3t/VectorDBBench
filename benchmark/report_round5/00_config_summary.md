# Benchmark Report — Round 5 (Cohere-Large-10M, Serial Only)

## Dataset

| Property | Value |
|----------|-------|
| Name | Cohere-Large-10M |
| Vectors | 10,000,000 |
| Dimensions | 768 |
| Queries | 1,000 |
| Distance | cosine |
| K | 10 |
| Runs/point | 5 |
| Warmup | 1,000 |

## VM

| Property | Value |
|----------|-------|
| SKU | Standard_D32s_v6 |
| vCPU | 32 |
| RAM | 128 GB |
| Disk | 2 TB NVMe |
| PG | 17.7 (pgenv) |
| pgvector | 0.8.1 |
| pg_diskann | 0.6.3 |

## PG Tuning (Same as Round 3)

| Parameter | Value |
|-----------|-------|
| shared_buffers | 32GB |
| effective_cache_size | 96GB |
| work_mem | 1GB |
| maintenance_work_mem | 32GB |
| max_worker_processes | 32 |
| max_parallel_workers | 32 |
| max_parallel_maintenance_workers | 28 |
| max_parallel_workers_per_gather | 4 |
| effective_io_concurrency | 200 |
| random_page_cost | 1.1 |
| wal_level | minimal |
| max_wal_senders | 0 |
| synchronous_commit | off |
| full_page_writes | off |
| max_wal_size | 4GB |
| wal_buffers | 64MB |
| checkpoint_timeout | 900 |
| huge_pages | on (18,000 × 2 MB = 36 GB) |
| jit | off |

## Index Configurations

| Name | Type | Build Params | Size | Build Time |
|------|------|-------------|------|------------|
| hnsw_m32 | hnsw | m=32, ef_construction=256 | 38.1 GB | 4992s (83 min) |
| diskann_r32 | diskann | max_neighbors=32, l_value_ib=200 | 39.8 GB | 4051s (68 min) |
| diskann_r64 | diskann | max_neighbors=64, l_value_ib=200 | 41.4 GB | 6638s (111 min) |

## Serial Results (10M vectors, single-threaded)

| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |
|-----------|-------------|-----|-----------|--------|--------|--------|----------|
| hnsw_m32 | ef=10 | 944 | 0.8621 | 1.01 | 1.54 | 1.80 | 2.05 |
| hnsw_m32 | ef=20 | 679 | 0.9316 | 1.43 | 2.16 | 2.58 | 2.80 |
| hnsw_m32 | ef=40 | 460 | 0.9636 | 2.16 | 2.98 | 3.44 | 4.09 |
| hnsw_m32 | ef=64 | 331 | 0.9803 | 3.03 | 4.12 | 4.64 | 5.02 |
| hnsw_m32 | ef=100 | 230 | 0.9873 | 4.38 | 5.92 | 6.30 | 7.52 |
| hnsw_m32 | ef=128 | 186 | 0.9890 | 5.41 | 7.32 | 7.72 | 8.27 |
| hnsw_m32 | ef=200 | 126 | 0.9930 | 8.02 | 10.91 | 11.44 | 11.88 |
| hnsw_m32 | ef=256 | 100 | 0.9943 | 10.19 | 13.59 | 14.28 | 14.90 |
| hnsw_m32 | ef=400 | 66 | 0.9966 | 15.19 | 20.26 | 21.37 | 22.77 |
| hnsw_m32 | ef=512 | 50 | 0.9976 | 20.36 | 26.86 | 28.34 | 29.88 |
| diskann_r32 | L=10 | 721 | 0.8384 | 1.32 | 1.85 | 2.06 | 2.54 |
| diskann_r32 | L=20 | 607 | 0.8977 | 1.59 | 2.24 | 2.58 | 3.20 |
| diskann_r32 | L=30 | 516 | 0.9199 | 1.89 | 2.59 | 3.07 | 3.84 |
| diskann_r32 | L=50 | 392 | 0.9501 | 2.51 | 3.26 | 3.97 | 4.68 |
| diskann_r32 | L=75 | 306 | 0.9625 | 3.27 | 4.08 | 4.89 | 5.63 |
| diskann_r32 | L=100 | 247 | 0.9698 | 4.07 | 5.05 | 5.64 | 6.60 |
| diskann_r32 | L=150 | 177 | 0.9811 | 5.72 | 6.97 | 7.80 | 9.82 |
| diskann_r32 | L=200 | 137 | 0.9837 | 7.38 | 9.14 | 10.07 | 12.03 |
| diskann_r32 | L=300 | 88 | 0.9868 | 11.43 | 14.75 | 15.88 | 17.50 |
| diskann_r32 | L=400 | 64 | 0.9893 | 15.71 | 20.92 | 22.52 | 23.44 |
| diskann_r64 | L=10 | 487 | 0.9271 | 2.01 | 2.82 | 3.31 | 3.65 |
| diskann_r64 | L=20 | 385 | 0.9547 | 2.56 | 3.47 | 3.84 | 4.53 |
| diskann_r64 | L=30 | 318 | 0.9657 | 3.10 | 4.11 | 4.65 | 6.11 |
| diskann_r64 | L=50 | 234 | 0.9806 | 4.27 | 5.59 | 6.23 | 7.17 |
| diskann_r64 | L=75 | 173 | 0.9868 | 5.81 | 7.59 | 8.31 | 9.86 |
| diskann_r64 | L=100 | 135 | 0.9892 | 7.40 | 9.96 | 10.99 | 11.73 |
| diskann_r64 | L=150 | 89 | 0.9932 | 11.18 | 15.63 | 17.13 | 18.07 |
| diskann_r64 | L=200 | 64 | 0.9946 | 15.44 | 22.09 | 24.10 | 25.88 |
| diskann_r64 | L=300 | 40 | 0.9959 | 24.98 | 36.92 | 40.63 | 44.06 |
| diskann_r64 | L=400 | 24 | 0.9967 | 42.11 | 61.16 | 68.63 | 76.17 |

## Recall-Matched QPS Comparison (HNSW vs DiskANN)

Comparing at similar recall levels (HNSW advantage shown):

| Recall Target | HNSW (ef) | DiskANN-r32 (L) | DiskANN-r64 (L) | HNSW QPS | DA-r32 QPS | DA-r64 QPS | HNSW vs r32 | HNSW vs r64 |
|---------------|-----------|------------------|------------------|----------|------------|------------|-------------|-------------|
| ~0.86 | ef=10 (0.8621) | L=10 (0.8384) | — | 944 | 721 | — | **+31%** | — |
| ~0.93 | ef=20 (0.9316) | L=30 (0.9199) | L=10 (0.9271) | 679 | 516 | 487 | **+32%** | **+39%** |
| ~0.96 | ef=40 (0.9636) | L=75 (0.9625) | L=30 (0.9657) | 460 | 306 | 318 | **+50%** | **+45%** |
| ~0.98 | ef=64 (0.9803) | L=150 (0.9811) | L=50 (0.9806) | 331 | 177 | 234 | **+87%** | **+41%** |
| ~0.987 | ef=100 (0.9873) | L=200 (0.9837) | L=75 (0.9868) | 230 | 137 | 173 | **+68%** | **+33%** |
| ~0.989 | ef=128 (0.9890) | L=400 (0.9893) | L=100 (0.9892) | 186 | 64 | 135 | **+191%** | **+38%** |
| ~0.993 | ef=200 (0.9930) | — | L=150 (0.9932) | 126 | — | 89 | — | **+42%** |
| ~0.995 | ef=256 (0.9943) | — | L=200 (0.9946) | 100 | — | 64 | — | **+56%** |
| ~0.997 | ef=400 (0.9966) | — | L=300 (0.9959) | 66 | — | 40 | — | **+65%** |
| ~0.997 | ef=512 (0.9976) | — | L=400 (0.9967) | 50 | — | 24 | — | **+108%** |

**HNSW wins at every recall level**, with advantages ranging from +31% to +191%.

## Round 3 (1M) → Round 5 (10M) Scaling Comparison

How performance degrades when going from 1M to 10M vectors:

| Algorithm | Param | R3 QPS (1M) | R5 QPS (10M) | QPS Drop | R3 Recall | R5 Recall | Recall Drop |
|-----------|-------|-------------|--------------|----------|-----------|-----------|-------------|
| hnsw_m32 | ef=10 | 1048 | 944 | −10% | 0.8945 | 0.8621 | −0.032 |
| hnsw_m32 | ef=100 | 250 | 230 | −8% | 0.9918 | 0.9873 | −0.005 |
| hnsw_m32 | ef=256 | 110 | 100 | −9% | 0.9980 | 0.9943 | −0.004 |
| hnsw_m32 | ef=512 | 60 | 50 | −17% | 0.9991 | 0.9976 | −0.002 |
| diskann_r32 | L=10 | 851 | 721 | −15% | 0.8945 | 0.8384 | −0.056 |
| diskann_r32 | L=100 | 266 | 247 | −7% | 0.9824 | 0.9698 | −0.013 |
| diskann_r32 | L=200 | 148 | 137 | −7% | 0.9912 | 0.9837 | −0.008 |
| diskann_r32 | L=400 | 70 | 64 | −9% | 0.9950 | 0.9893 | −0.006 |
| diskann_r64 | L=10 | 563 | 487 | −13% | 0.9436 | 0.9271 | −0.017 |
| diskann_r64 | L=100 | 152 | 135 | −11% | 0.9931 | 0.9892 | −0.004 |
| diskann_r64 | L=200 | 74 | 64 | −14% | 0.9971 | 0.9946 | −0.003 |
| diskann_r64 | L=400 | 33 | 24 | −27% | 0.9988 | 0.9967 | −0.002 |

### Observations

- **HNSW scales better** from 1M→10M: QPS drops only 8–17% while DiskANN drops 7–27%.
- **Recall degradation** is modest across all algorithms at 10M — the indexes handle the 10× scale increase well.
- **DiskANN-r64 suffers most** at high search effort (L=400): 27% QPS drop and P99 climbs to 68.6 ms.

## Build Time & Size Comparison (1M → 10M)

| Index | R3 Time (1M) | R5 Time (10M) | Growth | R3 Size | R5 Size | Growth |
|-------|-------------|---------------|--------|---------|---------|--------|
| hnsw_m32 | 268s | 4992s | 18.6× | 3.8 GB | 38.1 GB | 10.0× |
| diskann_r32 | 291s | 4051s | 13.9× | 4.0 GB | 39.8 GB | 10.0× |
| diskann_r64 | 457s | 6638s | 14.5× | 4.2 GB | 41.4 GB | 9.9× |

### Observations

- Index sizes scale linearly (~10×) as expected for a 10× data increase.
- **DiskANN-r32 builds fastest** at 10M (68 min) — 19% faster than HNSW (83 min). At 1M it was 9% slower.
- **HNSW build cost grows super-linearly** (18.6×) at 10M compared to DiskANN (13.9–14.5×).
- **DiskANN has a build-time advantage at larger scale**, even though HNSW was faster at 1M.

## Key Findings

1. **HNSW still wins at 10M on this VM** — At every recall level, HNSW delivers 31–191% higher QPS than DiskANN.

2. **128 GB RAM is still sufficient** — At 10M, indexes are 38–41 GB and the base table is ~29 GB. Total data (~70 GB) fits within shared_buffers (32 GB) + OS page cache (96 GB), so even at 10M, data is largely memory-resident.

3. **DiskANN builds faster at scale** — DiskANN-r32 built in 68 min vs HNSW's 83 min (18% faster). HNSW's build cost grows super-linearly while DiskANN grows sub-linearly per vector.

4. **HNSW's advantage narrowed at the low-recall operating point** — At ~0.86 recall, HNSW is +31% faster (vs +23% at 1M for a similar recall band). But at mid- to high-recall, the gap has actually widened.

5. **DiskANN-r64 shows the worst scaling** — At L=400, QPS dropped 27% (33→24) and P99 jumped to 68.6 ms. The wider graph (64 neighbors) does more random I/O per hop.

6. **To observe DiskANN's disk-based advantage**, a test with either:
   - Much larger dataset (50M+ vectors) that exceeds RAM, or
   - A memory-constrained VM (e.g., 32 GB RAM) where indexes spill to NVMe
   would be needed.

## Plots

| Plot | Description |
|------|-------------|
| 01_recall_vs_qps.png | Recall–QPS Pareto frontier (main result) |
| 02_build_time_and_size.png | Index build time and disk footprint |
| 03_recall_qps_bubble.png | Bubble chart: recall vs QPS vs build time |
| 04_recall_vs_p50.png | Recall vs median latency |
| 05_recall_vs_p95.png | Recall vs P95 latency |
| 06_recall_vs_p99.png | Recall vs P99 latency |
| 07_recall_vs_p999.png | Recall vs P99.9 latency |
| 08_combined_latency.png | All latency percentiles combined |
| 10_concurrent_scaling.png | Concurrent scaling (no data — serial only) |
