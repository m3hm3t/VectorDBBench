```markdown
# Benchmark Report — Round 6 (Bioasq-Medium-1M, 1024-dim)

## Dataset

| Property | Value |
|----------|-------|
| Name | Bioasq-Medium-1M |
| Vectors | 1,000,000 |
| Dimensions | 1024 |
| Queries | 3,106 |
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

## PG Tuning (Same as Rounds 3–5)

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
| hnsw_m32 | hnsw | m=32, ef_construction=256 | 7.6 GB | 267s (4.5 min) |
| diskann_r32 | diskann | max_neighbors=32, l_value_ib=200 | 7.8 GB | 302s (5.0 min) |
| diskann_r64 | diskann | max_neighbors=64, l_value_ib=200 | 8.0 GB | 500s (8.3 min) |

## Serial Results (1M vectors, 1024-dim, single-threaded)

| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |
|-----------|-------------|-----|-----------|--------|--------|--------|----------|
| hnsw_m32 | ef=10 | 999 | 0.6949 | 0.96 | 1.46 | 1.67 | 2.09 |
| hnsw_m32 | ef=20 | 724 | 0.7838 | 1.34 | 2.00 | 2.46 | 2.76 |
| hnsw_m32 | ef=40 | 493 | 0.8589 | 1.99 | 2.93 | 3.53 | 4.48 |
| hnsw_m32 | ef=64 | 358 | 0.8975 | 2.78 | 3.92 | 4.71 | 5.74 |
| hnsw_m32 | ef=100 | 258 | 0.9280 | 3.85 | 5.38 | 6.28 | 8.00 |
| hnsw_m32 | ef=128 | 213 | 0.9401 | 4.68 | 6.53 | 7.47 | 8.78 |
| hnsw_m32 | ef=200 | 150 | 0.9573 | 6.59 | 9.26 | 10.37 | 11.94 |
| hnsw_m32 | ef=256 | 121 | 0.9655 | 8.13 | 11.47 | 12.71 | 14.05 |
| hnsw_m32 | ef=400 | 83 | 0.9769 | 11.94 | 16.77 | 18.22 | 19.43 |
| hnsw_m32 | ef=512 | 66 | 0.9819 | 14.84 | 20.91 | 22.61 | 24.57 |
| diskann_r32 | L=10 | 773 | 0.7506 | 1.25 | 1.72 | 2.00 | 2.33 |
| diskann_r32 | L=20 | 624 | 0.8056 | 1.55 | 2.13 | 2.57 | 3.04 |
| diskann_r32 | L=30 | 530 | 0.8382 | 1.83 | 2.50 | 3.03 | 3.56 |
| diskann_r32 | L=50 | 407 | 0.8777 | 2.40 | 3.23 | 3.92 | 4.80 |
| diskann_r32 | L=75 | 316 | 0.9068 | 3.13 | 4.04 | 4.71 | 5.77 |
| diskann_r32 | L=100 | 257 | 0.9241 | 3.85 | 4.93 | 5.79 | 8.29 |
| diskann_r32 | L=150 | 190 | 0.9426 | 5.25 | 6.66 | 7.61 | 10.04 |
| diskann_r32 | L=200 | 148 | 0.9540 | 6.65 | 8.62 | 9.89 | 12.82 |
| diskann_r32 | L=300 | 99 | 0.9691 | 9.80 | 13.56 | 15.06 | 17.64 |
| diskann_r32 | L=400 | 74 | 0.9758 | 13.26 | 18.77 | 20.73 | 22.66 |
| diskann_r64 | L=10 | 485 | 0.8228 | 1.98 | 2.81 | 3.27 | 3.91 |
| diskann_r64 | L=20 | 383 | 0.8659 | 2.53 | 3.47 | 4.25 | 4.73 |
| diskann_r64 | L=30 | 316 | 0.8933 | 3.10 | 4.21 | 5.12 | 6.40 |
| diskann_r64 | L=50 | 238 | 0.9203 | 4.15 | 5.48 | 6.53 | 8.89 |
| diskann_r64 | L=75 | 181 | 0.9407 | 5.47 | 7.21 | 8.65 | 11.43 |
| diskann_r64 | L=100 | 145 | 0.9516 | 6.79 | 9.17 | 10.68 | 13.53 |
| diskann_r64 | L=150 | 102 | 0.9659 | 9.47 | 13.73 | 15.55 | 19.90 |
| diskann_r64 | L=200 | 76 | 0.9750 | 12.82 | 19.06 | 21.49 | 25.86 |
| diskann_r64 | L=300 | 50 | 0.9828 | 19.37 | 30.57 | 34.36 | 40.37 |
| diskann_r64 | L=400 | 35 | 0.9874 | 26.79 | 44.12 | 50.39 | 57.73 |

## Recall-Matched QPS Comparison (HNSW vs DiskANN)

Comparing at the closest available recall levels:

| Recall Target | HNSW (ef) | DiskANN-r32 (L) | DiskANN-r64 (L) | HNSW QPS | DA-r32 QPS | DA-r64 QPS | HNSW vs r32 | HNSW vs r64 |
|---------------|-----------|------------------|------------------|----------|------------|------------|-------------|-------------|
| ~0.86 | ef=40 (0.8589) | L=50 (0.8777) | L=20 (0.8659) | 493 | 407 | 383 | **+21%** | **+29%** |
| ~0.90 | ef=64 (0.8975) | L=75 (0.9068) | L=30 (0.8933) | 358 | 316 | 316 | **+13%** | **+13%** |
| ~0.92 | ef=100 (0.9280) | L=100 (0.9241) | L=50 (0.9203) | 258 | 257 | 238 | **≈0%** | **+8%** |
| ~0.94 | ef=128 (0.9401) | L=150 (0.9426) | L=75 (0.9407) | 213 | 190 | 181 | **+12%** | **+18%** |
| ~0.95 | ef=200 (0.9573) | L=200 (0.9540) | L=100 (0.9516) | 150 | 148 | 145 | **≈0%** | **+3%** |
| ~0.965 | ef=256 (0.9655) | L=300 (0.9691) | L=150 (0.9659) | 121 | 99 | 102 | **+22%** | **+19%** |
| ~0.975 | ef=400 (0.9769) | L=400 (0.9758) | L=200 (0.9750) | 83 | 74 | 76 | **+12%** | **+9%** |
| ~0.982 | ef=512 (0.9819) | — | L=300 (0.9828) | 66 | — | 50 | — | **+32%** |
| ~0.987 | — | — | L=400 (0.9874) | — | — | 35 | — | — |

### Key observation: HNSW advantage is dramatically smaller on Bioasq than on Cohere

On Cohere 1M (Round 3), HNSW led by **+23% to +97%**. On Bioasq 1M (Round 6):
- At ~0.92 recall: HNSW and DiskANN-r32 are **tied** (258 vs 257 QPS)
- At ~0.95 recall: HNSW and DiskANN-r32 are **tied** (150 vs 148 QPS)
- HNSW's advantage ranges from **≈0% to +32%**, far smaller than Cohere's +23% to +97%
- DiskANN-r64 reaches higher max recall (0.9874) than HNSW at ef=512 (0.9819) within the tested parameter range

## Cross-Dataset Comparison: Round 3 (Cohere 768d) vs Round 6 (Bioasq 1024d)

Both datasets are 1M vectors on the same VM with identical PG config. Differences: Bioasq is 1024-dim (vs 768), has 3,106 queries (vs 1,000), and different data distribution.

### Same-Parameter Recall and QPS Changes

| Algorithm | Param | R3 QPS (Cohere) | R6 QPS (Bioasq) | QPS Δ | R3 Recall | R6 Recall | Recall Δ |
|-----------|-------|-----------------|-----------------|-------|-----------|-----------|----------|
| hnsw_m32 | ef=10 | 1048 | 999 | −5% | 0.8945 | 0.6949 | **−0.200** |
| hnsw_m32 | ef=100 | 250 | 258 | +3% | 0.9918 | 0.9280 | **−0.064** |
| hnsw_m32 | ef=256 | 110 | 121 | +10% | 0.9980 | 0.9655 | **−0.033** |
| hnsw_m32 | ef=512 | 60 | 66 | +10% | 0.9991 | 0.9819 | **−0.017** |
| diskann_r32 | L=10 | 851 | 773 | −9% | 0.8945 | 0.7506 | **−0.144** |
| diskann_r32 | L=100 | 266 | 257 | −3% | 0.9824 | 0.9241 | **−0.058** |
| diskann_r32 | L=200 | 148 | 148 | 0% | 0.9912 | 0.9540 | **−0.037** |
| diskann_r32 | L=400 | 70 | 74 | +6% | 0.9950 | 0.9758 | **−0.019** |
| diskann_r64 | L=10 | 563 | 485 | −14% | 0.9436 | 0.8228 | **−0.121** |
| diskann_r64 | L=100 | 152 | 145 | −5% | 0.9931 | 0.9516 | **−0.042** |
| diskann_r64 | L=200 | 74 | 76 | +3% | 0.9971 | 0.9750 | **−0.022** |
| diskann_r64 | L=400 | 33 | 35 | +6% | 0.9988 | 0.9874 | **−0.011** |

### Observations

- **Recall is substantially lower on Bioasq** at every parameter setting. The 1024-dim data is harder to search — a direct consequence of the curse of dimensionality.
- **QPS is surprisingly similar** (within ±14%). The 33% more dimensions add compute cost per distance calculation, but this is partially offset by the 3× more queries providing better cache amortization.
- **The recall gap shrinks at higher search effort** — HNSW ef=512 loses 0.017 recall on Bioasq vs 0.200 at ef=10. The algorithms recover accuracy by doing more work, as expected.
- **HNSW's recall drops more than DiskANN's at low search effort** — HNSW ef=10 loses 0.200 recall while DiskANN-r32 L=10 loses 0.144. The Vamana graph (DiskANN) appears more resilient to the curse of dimensionality at greedy search depths.

### Recall-Matched Cross-Dataset QPS: How much QPS do you lose to reach the same recall on Bioasq?

| Target Recall | Cohere Algo/Param (QPS) | Bioasq Algo/Param (QPS) | QPS Cost |
|---------------|------------------------|------------------------|----------|
| ~0.90 HNSW | ef=10 (1048) | ef=64 (358) | **−66%** |
| ~0.95 HNSW | ef=20 (775) | ef=200 (150) | **−81%** |
| ~0.98 HNSW | ef=40 (505) | ef=512 (66) | **−87%** |
| ~0.90 DA-r32 | L=10 (851) | L=75 (316) | **−63%** |
| ~0.95 DA-r32 | L=30 (563) | L=200 (148) | **−74%** |
| ~0.98 DA-r64 | L=30 (353) | L=300 (50) | **−86%** |

To reach the same recall on Bioasq 1024-dim as Cohere 768-dim, QPS drops by **63–87%**. Higher dimensionality is extremely costly for search quality at a given throughput level.

## Build Time & Size Comparison (Cohere 768d → Bioasq 1024d, both 1M)

| Index | R3 Time (768d) | R6 Time (1024d) | Growth | R3 Size (768d) | R6 Size (1024d) | Growth |
|-------|---------------|-----------------|--------|----------------|-----------------|--------|
| hnsw_m32 | 268s | 267s | 1.0× | 3.8 GB | 7.6 GB | 2.0× |
| diskann_r32 | 291s | 302s | 1.04× | 4.0 GB | 7.8 GB | 2.0× |
| diskann_r64 | 457s | 500s | 1.09× | 4.2 GB | 8.0 GB | 1.9× |

### Observations

- **Build times are virtually identical** despite 33% more dimensions. The graph construction cost is dominated by graph traversal overhead, not distance computation. Distance computation for 1024-dim vs 768-dim is ~1.3× more work per pair, but with SIMD this is largely pipelined.
- **Index sizes roughly double**. The base vector data (stored in the index for distance recomputation) goes from 768×4=3,072 bytes to 1024×4=4,096 bytes per vector — a 1.33× increase. The remaining size growth comes from PG page overhead and alignment.

## Key Findings

1. **HNSW still wins, but barely** — On Bioasq 1024-dim, HNSW's advantage over DiskANN drops from +23–97% (Cohere) to **≈0–32%**. At mid-recall (~0.92–0.95), HNSW and DiskANN-r32 are essentially **tied**.

2. **Bioasq 1024-dim is a much harder search problem** — Achieving 0.98 recall requires ef=512 (max tested) on HNSW, versus only ef=40 on Cohere. The curse of dimensionality dominates: to reach the same recall, QPS drops 63–87%.

3. **DiskANN handles higher dimensions relatively better** — HNSW recall drops 0.200 at ef=10 going from Cohere→Bioasq, while DiskANN-r32 drops 0.144 at L=10. The Vamana graph construction appears more resilient to higher dimensions.

4. **DiskANN-r64 reaches the highest recall** — At L=400, DiskANN-r64 achieves 0.9874, exceeding HNSW's 0.9819 at ef=512 within the tested range. For applications requiring the absolute best recall, DiskANN-r64 offers a path to 0.987+ that HNSW cannot reach without very large ef values.

5. **Build times are dimension-insensitive** — Build times are nearly identical between 768-dim (Cohere) and 1024-dim (Bioasq) at 1M vectors. Index sizes double due to the stored vectors, but the graph construction cost is unaffected.

6. **Tail latency is a DiskANN weakness** — At high recall, DiskANN-r64 P99.9 reaches 57.7 ms (L=400) vs HNSW's 24.6 ms (ef=512 at lower recall). DiskANN's graph traversal has more variance, likely due to longer paths in the Vamana graph.

7. **Dataset choice significantly impacts algorithm ranking** — The same hardware/config that showed HNSW with +23–97% advantages on Cohere shows it essentially tied with DiskANN on Bioasq. Benchmarking on a single dataset can be misleading.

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

```
