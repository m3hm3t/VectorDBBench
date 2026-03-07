# Benchmark Report — Round 7 (Multi-Dataset: Glove-1M + GIST-1M)

## Overview

Round 7 extends the benchmark to two new datasets with different dimensionality and distance metrics, testing how HNSW (pgvector 0.8.1) and DiskANN (pg_diskann 0.6.3) perform across varying data characteristics. Both datasets run on the same VM with identical PG config.

## Datasets

| Property | Glove-Medium-1M | GIST-Medium-1M |
|----------|----------------|----------------|
| Name | GloVe word vectors | GIST image descriptors |
| Vectors | 1,000,000 | 1,000,000 |
| Dimensions | 200 | 960 |
| Distance | cosine | L2 (Euclidean) |
| Queries | 1,000 (sampled) | 1,000 (sampled) |
| Ground truth | Brute-force computed | Brute-force computed |
| K | 10 | 10 |
| Runs/point | 5 | 5 |
| Warmup | 1,000 | 1,000 |

**Note:** Neither dataset has pre-computed ground truth on S3. Queries were sampled from the training data with a fixed seed (42) and brute-force nearest neighbors were computed locally.

## VM & Configuration

| Property | Value |
|----------|-------|
| SKU | Standard_D32s_v6 |
| vCPU | 32 |
| RAM | 128 GB |
| Disk | 2 TB NVMe |
| PG | 17.7 (pgenv) |
| pgvector | 0.8.1 |
| pg_diskann | 0.6.3 |

## PG Tuning (Same as Rounds 3–6)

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

---

# Part A — Glove-Medium-1M (200-dim, cosine)

## Index Configurations

| Name | Type | Build Params | Size | Build Time |
|------|------|-------------|------|------------|
| hnsw_m32 | hnsw | m=32, ef_construction=256 | 1.3 GB | 174s (2.9 min) |
| diskann_r32 | diskann | max_neighbors=32, l_value_ib=200 | 955 MB | 202s (3.4 min) |
| diskann_r64 | diskann | max_neighbors=64, l_value_ib=200 | 1.1 GB | 378s (6.3 min) |

## Serial Results (1M vectors, 200-dim, cosine, single-threaded)

| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |
|-----------|-------------|-----|-----------|--------|--------|--------|----------|
| hnsw_m32 | ef=10 | 1389 | 0.8098 | 0.66 | — | 1.33 | — |
| hnsw_m32 | ef=20 | 920 | 0.8547 | 1.03 | — | 1.97 | — |
| hnsw_m32 | ef=40 | 579 | 0.8968 | 1.70 | — | 3.13 | — |
| hnsw_m32 | ef=64 | 418 | 0.9136 | 2.43 | — | 3.87 | — |
| hnsw_m32 | ef=100 | 296 | 0.9263 | 3.45 | — | 5.32 | — |
| hnsw_m32 | ef=128 | 236 | 0.9328 | 4.35 | — | 6.21 | — |
| hnsw_m32 | ef=200 | 169 | 0.9415 | 6.03 | — | 8.70 | — |
| hnsw_m32 | ef=256 | 132 | 0.9475 | 7.74 | — | 11.00 | — |
| hnsw_m32 | ef=400 | 90 | 0.9572 | 11.34 | — | 16.22 | — |
| hnsw_m32 | ef=512 | 71 | 0.9622 | 14.20 | — | 20.77 | — |
| diskann_r32 | L=10 | 1122 | 0.7191 | 0.84 | — | 1.45 | — |
| diskann_r32 | L=20 | 836 | 0.7710 | 1.12 | — | 2.08 | — |
| diskann_r32 | L=30 | 700 | 0.7964 | 1.35 | — | 2.53 | — |
| diskann_r32 | L=50 | 553 | 0.8234 | 1.75 | — | 3.08 | — |
| diskann_r32 | L=75 | 417 | 0.8481 | 2.34 | — | 4.24 | — |
| diskann_r32 | L=100 | 335 | 0.8637 | 2.91 | — | 5.16 | — |
| diskann_r32 | L=150 | 236 | 0.8866 | 4.18 | — | 7.64 | — |
| diskann_r32 | L=200 | 179 | 0.8961 | 5.50 | — | 9.97 | — |
| diskann_r32 | L=300 | 109 | 0.9118 | 9.11 | — | 15.54 | — |
| diskann_r32 | L=400 | 76 | 0.9221 | 12.96 | — | 21.74 | — |
| diskann_r64 | L=10 | 672 | 0.8584 | 1.41 | — | 2.59 | — |
| diskann_r64 | L=20 | 493 | 0.8913 | 1.94 | — | 3.82 | — |
| diskann_r64 | L=30 | 434 | 0.9060 | 2.22 | — | 4.28 | — |
| diskann_r64 | L=50 | 307 | 0.9164 | 3.24 | — | 5.91 | — |
| diskann_r64 | L=75 | 219 | 0.9243 | 4.55 | — | 7.93 | — |
| diskann_r64 | L=100 | 165 | 0.9306 | 6.00 | — | 10.75 | — |
| diskann_r64 | L=150 | 102 | 0.9381 | 9.65 | — | 17.06 | — |
| diskann_r64 | L=200 | 74 | 0.9421 | 13.36 | — | 24.30 | — |
| diskann_r64 | L=300 | 42 | 0.9520 | 22.78 | — | 42.94 | — |
| diskann_r64 | L=400 | 29 | 0.9596 | 33.00 | — | 65.47 | — |

## Recall-Matched QPS Comparison — Glove (HNSW vs DiskANN)

| Recall Target | HNSW (ef) | DA-r32 (L) | DA-r64 (L) | HNSW QPS | r32 QPS | r64 QPS | HNSW vs r32 | HNSW vs r64 |
|---------------|-----------|------------|------------|----------|---------|---------|-------------|-------------|
| ~0.86 | ef=20 (0.855) | L=75 (0.848) | L=10 (0.858) | 920 | 417 | 672 | **+121%** | **+37%** |
| ~0.90 | ef=40 (0.897) | L=200 (0.896) | L=20 (0.891) | 579 | 179 | 493 | **+223%** | **+17%** |
| ~0.91 | ef=64 (0.914) | L=300 (0.912) | L=50 (0.916) | 418 | 109 | 307 | **+284%** | **+36%** |
| ~0.925 | ef=100 (0.926) | L=400 (0.922) | L=75 (0.924) | 296 | 76 | 219 | **+289%** | **+35%** |
| ~0.93 | ef=128 (0.933) | — | L=100 (0.931) | 236 | — | 165 | — | **+43%** |
| ~0.94 | ef=200 (0.942) | — | L=200 (0.942) | 169 | — | 74 | — | **+128%** |
| ~0.95 | ef=256 (0.948) | — | L=300 (0.952) | 132 | — | 42 | — | **+214%** |
| ~0.96 | ef=400 (0.957) | — | L=400 (0.960) | 90 | — | 29 | — | **+210%** |
| ~0.962 | ef=512 (0.962) | — | — | 71 | — | — | — | — |

### Key Glove Observations

- **HNSW dominates massively on Glove 200-dim.** At mid-recall (~0.90), HNSW is 3.2× faster than DiskANN-r32 and 1.4× faster than r64. At high recall (~0.95–0.96), HNSW is 2.1–3.1× faster than r64.
- **DiskANN-r32 has a recall ceiling of 0.922.** Even at maximum tested L=400, r32 cannot reach 0.93 recall. This is inadequate for most production use cases.
- **DiskANN-r64 hits a "QPS cliff" above 0.93 recall.** Between L=100 (R=0.931, 165 QPS) and L=200 (R=0.942, 74 QPS), QPS drops 55% for just +0.011 recall improvement. Meanwhile HNSW maintains smooth QPS scaling throughout.
- **Maximum achieved recall is low for all algorithms.** HNSW peaks at 0.9622, DiskANN-r64 at 0.9596. This is significantly lower than Cohere (0.999) or GIST (0.996). GloVe word vectors appear to be intrinsically harder for graph-based indexes, possibly due to the data distribution in low-dimensional space.

---

# Part B — GIST-Medium-1M (960-dim, L2)

## Index Configurations

| Name | Type | Build Params | Size | Build Time |
|------|------|-------------|------|------------|
| hnsw_m32 | hnsw | m=32, ef_construction=256 | 7.5 GB | 356s (5.9 min) |
| diskann_r32 | diskann | max_neighbors=32, l_value_ib=200 | 4.0 GB | 296s (4.9 min) |
| diskann_r64 | diskann | max_neighbors=64, l_value_ib=200 | 4.2 GB | 452s (7.5 min) |

## Serial Results (1M vectors, 960-dim, L2, single-threaded)

| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |
|-----------|-------------|-----|-----------|--------|--------|--------|----------|
| hnsw_m32 | ef=10 | 888 | 0.8220 | 1.09 | — | 1.74 | — |
| hnsw_m32 | ef=20 | 612 | 0.8915 | 1.64 | — | 2.45 | — |
| hnsw_m32 | ef=40 | 390 | 0.9366 | 2.65 | — | 3.35 | — |
| hnsw_m32 | ef=64 | 275 | 0.9595 | 3.81 | — | 4.55 | — |
| hnsw_m32 | ef=100 | 190 | 0.9766 | 5.50 | — | 6.68 | — |
| hnsw_m32 | ef=128 | 158 | 0.9829 | 6.65 | — | 7.88 | — |
| hnsw_m32 | ef=200 | 109 | 0.9891 | 9.64 | — | 11.75 | — |
| hnsw_m32 | ef=256 | 89 | 0.9916 | 11.89 | — | 14.50 | — |
| hnsw_m32 | ef=400 | 62 | 0.9956 | 16.90 | — | 20.99 | — |
| hnsw_m32 | ef=512 | 51 | 0.9962 | 20.57 | — | 25.89 | — |
| diskann_r32 | L=10 | 746 | 0.7597 | 1.33 | — | 1.89 | — |
| diskann_r32 | L=20 | 592 | 0.8221 | 1.67 | — | 2.39 | — |
| diskann_r32 | L=30 | 499 | 0.8633 | 2.01 | — | 2.76 | — |
| diskann_r32 | L=50 | 378 | 0.9029 | 2.70 | — | 3.53 | — |
| diskann_r32 | L=75 | 288 | 0.9275 | 3.60 | — | 4.36 | — |
| diskann_r32 | L=100 | 234 | 0.9427 | 4.42 | — | 5.23 | — |
| diskann_r32 | L=150 | 170 | 0.9621 | 6.15 | — | 7.20 | — |
| diskann_r32 | L=200 | 132 | 0.9714 | 7.87 | — | 9.55 | — |
| diskann_r32 | L=300 | 87 | 0.9806 | 12.06 | — | 15.14 | — |
| diskann_r32 | L=400 | 64 | 0.9852 | 16.34 | — | 21.20 | — |
| diskann_r64 | L=10 | 484 | 0.8702 | 2.09 | — | 3.00 | — |
| diskann_r64 | L=20 | 366 | 0.9179 | 2.83 | — | 3.82 | — |
| diskann_r64 | L=30 | 307 | 0.9404 | 3.39 | — | 4.45 | — |
| diskann_r64 | L=50 | 226 | 0.9625 | 4.64 | — | 5.73 | — |
| diskann_r64 | L=75 | 165 | 0.9744 | 6.37 | — | 7.98 | — |
| diskann_r64 | L=100 | 132 | 0.9817 | 7.98 | — | 10.30 | — |
| diskann_r64 | L=150 | 90 | 0.9875 | 11.82 | — | 15.68 | — |
| diskann_r64 | L=200 | 67 | 0.9910 | 15.73 | — | 21.87 | — |
| diskann_r64 | L=300 | 43 | 0.9940 | 24.18 | — | 35.50 | — |
| diskann_r64 | L=400 | 31 | 0.9958 | 33.36 | — | 50.58 | — |

## Recall-Matched QPS Comparison — GIST (HNSW vs DiskANN)

| Recall Target | HNSW (ef) | DA-r32 (L) | DA-r64 (L) | HNSW QPS | r32 QPS | r64 QPS | HNSW vs r32 | HNSW vs r64 |
|---------------|-----------|------------|------------|----------|---------|---------|-------------|-------------|
| ~0.82 | ef=10 (0.822) | L=20 (0.822) | — | 888 | 592 | — | **+50%** | — |
| ~0.87 | — | L=30 (0.863) | L=10 (0.870) | — | 499 | 484 | — | — |
| ~0.90 | ef=20 (0.892) | L=50 (0.903) | — | 612 | 378 | — | **+62%** | — |
| ~0.94 | ef=40 (0.937) | L=100 (0.943) | L=30 (0.940) | 390 | 234 | 307 | **+67%** | **+27%** |
| ~0.96 | ef=64 (0.960) | L=150 (0.962) | L=50 (0.963) | 275 | 170 | 226 | **+62%** | **+22%** |
| ~0.977 | ef=100 (0.977) | L=200 (0.971) | L=75 (0.974) | 190 | 132 | 165 | **+44%** | **+15%** |
| ~0.983 | ef=128 (0.983) | L=300 (0.981) | L=100 (0.982) | 158 | 87 | 132 | **+82%** | **+20%** |
| ~0.989 | ef=200 (0.989) | L=400 (0.985) | L=150 (0.988) | 109 | 64 | 90 | **+70%** | **+21%** |
| ~0.992 | ef=256 (0.992) | — | L=200 (0.991) | 89 | — | 67 | — | **+33%** |
| ~0.995 | ef=400 (0.996) | — | L=300 (0.994) | 62 | — | 43 | — | **+44%** |
| ~0.996 | ef=512 (0.996) | — | L=400 (0.996) | 51 | — | 31 | — | **+65%** |

### Key GIST Observations

- **HNSW wins consistently** across all recall levels on GIST 960-dim, by +15% to +82% vs DiskANN.
- **DiskANN-r64 is much more competitive than r32.** At ~0.96 recall, r64 is only 22% behind HNSW while r32 trails by 62%. The wider graph (64 neighbors) helps significantly at high dimensions.
- **Both algorithms reach near-perfect recall.** HNSW achieves 0.9962 (ef=512), DiskANN-r64 achieves 0.9958 (L=400) — essentially identical peak recall. This is dramatically different from Glove, where peak recall was only ~0.96.
- **DiskANN indexes are 47% smaller** than HNSW (4.0–4.2 GB vs 7.5 GB). At 960-dim, the stored vectors dominate index size, and DiskANN's more compact representation saves substantial space.
- **DiskANN builds faster.** DiskANN-r32 builds in 296s vs HNSW's 356s (17% faster), despite both being graph-based.

---

# Cross-Dataset & Cross-Round Comparison

## Build Time & Index Size Across All Datasets (1M vectors)

| Dataset | Dim | hnsw_m32 Time | hnsw_m32 Size | da_r32 Time | da_r32 Size | da_r64 Time | da_r64 Size |
|---------|-----|--------------|--------------|------------|------------|------------|------------|
| Glove | 200 | 174s | 1.3 GB | 202s | 955 MB | 378s | 1.1 GB |
| Cohere | 768 | 268s | 3.8 GB | 291s | 4.0 GB | 457s | 4.2 GB |
| GIST | 960 | 356s | 7.5 GB | 296s | 4.0 GB | 452s | 4.2 GB |
| Bioasq | 1024 | 267s | 7.6 GB | 302s | 7.8 GB | 500s | 8.0 GB |

### Observations

- **HNSW index size scales steeply with dimension:** 1.3 GB (200d) → 3.8 GB (768d) → 7.5 GB (960d) → 7.6 GB (1024d). The jump from 200d to 960d is 5.8×, closely tracking the vector storage growth (960/200 × 4 bytes = 4.8×).
- **DiskANN size anomaly on GIST:** DA-r32 is 4.0 GB for both Cohere (768d) and GIST (960d), and Bioasq (1024d) is 7.8 GB. The GIST index is unexpectedly compact — possibly because pg_diskann uses a more efficient storage layout for L2 distance than for cosine, or the GIST data distribution leads to sparser graphs.
- **Build times are relatively insensitive to dimension** for DiskANN (202–302s for r32 across 200–1024d), confirming that graph traversal overhead dominates distance computation.

## HNSW vs DiskANN Advantage Across Datasets (at ~0.94 and ~0.96 recall)

| Dataset | Dim | Metric | HNSW vs DA-r64 @ ~0.94 | HNSW vs DA-r64 @ ~0.96 |
|---------|-----|--------|------------------------|------------------------|
| Glove | 200 | cosine | **+128%** (169 vs 74) | **+210%** (90 vs 29) |
| Cohere | 768 | cosine | **+40–52%** (Round 3) | **+52–97%** (Round 3) |
| GIST | 960 | L2 | **+27%** (390 vs 307) | **+22%** (275 vs 226) |
| Bioasq | 1024 | cosine | **+18%** (213 vs 181) | **+19%** (121 vs 102) |

### The HNSW advantage shrinks dramatically with dimension

At ~0.96 recall, HNSW's QPS advantage over DiskANN-r64:
- **200-dim (Glove): +210%** — HNSW is 3.1× faster
- **768-dim (Cohere): ~+70%** — HNSW is ~1.7× faster
- **960-dim (GIST): +22%** — HNSW is only 1.2× faster
- **1024-dim (Bioasq): +19%** — HNSW is only 1.2× faster

This is a clear and consistent trend. HNSW's multi-layer skip-list structure provides progressively less advantage as dimensionality increases and nearest-neighbor search becomes inherently harder.

## Maximum Achievable Recall (within tested parameters)

| Dataset | Dim | HNSW max R@10 | DA-r32 max R@10 | DA-r64 max R@10 |
|---------|-----|--------------|----------------|----------------|
| Glove | 200 | 0.9622 | 0.9221 | 0.9596 |
| Cohere | 768 | 0.9991 | 0.9950 | 0.9988 |
| GIST | 960 | 0.9962 | 0.9852 | 0.9958 |
| Bioasq | 1024 | 0.9819 | 0.9758 | 0.9874 |

- **Glove is the hardest dataset** — no algorithm reaches 0.97 recall. The 200-dim word embeddings have a distribution that limits graph-based search effectiveness. Word vectors cluster in complex low-dimensional manifolds where local graph neighborhoods struggle to capture all true nearest neighbors.
- **GIST achieves the second-highest recall** despite being 960-dim, because L2 distance on dense image descriptors exhibits more uniform local structure than cosine similarity on semantic embeddings.
- **Bioasq is hard but for a different reason** — 1024-dim with cosine distance means the curse of dimensionality limits recall at bounded search effort.

## QPS at Fixed Recall Cross-Dataset (HNSW only)

How much throughput do you get for R@10 ≈ 0.93 across datasets?

| Dataset | Dim | Closest HNSW Point | QPS | P50 ms |
|---------|-----|--------------------|----|--------|
| Cohere | 768 | ef=20, R=0.948 | 775 | 1.23 |
| GIST | 960 | ef=40, R=0.937 | 390 | 2.65 |
| Bioasq | 1024 | ef=128, R=0.940 | 213 | 4.68 |
| Glove | 200 | ef=128, R=0.933 | 236 | 4.35 |

Surprisingly, **Glove (200-dim) has lower QPS than GIST (960-dim) at the same recall.** This confirms Glove is intrinsically the hardest dataset — despite lower dimensionality, its data distribution requires more search effort to achieve acceptable recall. Dimensionality alone does not determine search difficulty.

---

# Key Findings

1. **HNSW's advantage is dimension-dependent.** The gap narrows from +210% at 200-dim to +19% at 1024-dim. At high dimensions, both algorithms face similar limits from the curse of dimensionality, eroding HNSW's structural advantage.

2. **Glove (200-dim) is paradoxically the hardest dataset.** Maximum recall is only 0.962 for HNSW — worse than 960-dim GIST (0.996) or 1024-dim Bioasq (0.982). Low dimensionality does not guarantee easy search. Data distribution matters more than dimensionality for recall ceilings.

3. **DiskANN-r32 is inadequate for Glove.** Peak recall of 0.9221 means r32 cannot serve applications requiring ≥0.93 recall. The 32-neighbor graph is insufficient for the complex clustering structure of word embeddings. On GIST and Bioasq, r32 reaches >0.98.

4. **DiskANN-r64 hits a "QPS cliff" on Glove above 0.93 recall.** QPS drops 55% (165→74) for just +0.011 recall improvement. HNSW does not exhibit this cliff, maintaining smooth throughput scaling. On GIST, DiskANN's QPS curve is smoother.

5. **DiskANN indexes are substantially smaller than HNSW on GIST.** DiskANN uses 4.0–4.2 GB vs HNSW's 7.5 GB (45% less). For memory-constrained deployments at high dimensions, DiskANN offers a significantly smaller footprint.

6. **GIST (960-dim, L2) is better-behaved than Bioasq (1024-dim, cosine).** Both are high-dimensional, but GIST achieves 0.996 recall while Bioasq peaks at 0.987. L2 distance on dense image descriptors may provide more uniform local neighborhoods than cosine similarity on sparse semantic embeddings.

7. **Data distribution, not just dimensionality, determines algorithm ranking.** Across four datasets, the HNSW advantage ranges from essentially tied (Bioasq) to 3× faster (Glove). Benchmarking on a single dataset — even a popular one — can be deeply misleading for real workload planning. Cross-dataset evaluation is essential.

8. **Build times remain fast across all datasets.** All indexes build in under 8.5 minutes for 1M vectors, regardless of dimensionality or dataset. The bottleneck is data loading (GIST took ~3.5 hours due to text COPY of 960-dim vectors), not index construction.

---

## Plots

### Glove-Medium-1M (200-dim, cosine)

| Plot | Description |
|------|-------------|
| glove_medium_1m/plots/01_recall_vs_qps.png | Recall–QPS Pareto frontier |
| glove_medium_1m/plots/02_build_time_and_size.png | Index build time and disk footprint |
| glove_medium_1m/plots/03_recall_qps_bubble.png | Recall vs QPS vs build time bubble |
| glove_medium_1m/plots/04_recall_vs_p50.png | Recall vs median latency |
| glove_medium_1m/plots/06_recall_vs_p99.png | Recall vs P99 latency |
| glove_medium_1m/plots/08_combined_latency.png | Combined latency percentiles |

### GIST-Medium-1M (960-dim, L2)

| Plot | Description |
|------|-------------|
| gist_medium_1m/plots/01_recall_vs_qps.png | Recall–QPS Pareto frontier |
| gist_medium_1m/plots/02_build_time_and_size.png | Index build time and disk footprint |
| gist_medium_1m/plots/03_recall_qps_bubble.png | Recall vs QPS vs build time bubble |
| gist_medium_1m/plots/04_recall_vs_p50.png | Recall vs median latency |
| gist_medium_1m/plots/06_recall_vs_p99.png | Recall vs P99 latency |
| gist_medium_1m/plots/08_combined_latency.png | Combined latency percentiles |
