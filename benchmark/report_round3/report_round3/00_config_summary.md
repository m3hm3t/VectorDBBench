# Benchmark Report — Round 3 (D32s_v6-Tuned PG Config)

## Dataset

| Property | Value |
|----------|-------|
| Name | Cohere-Medium-1M |
| Vectors | 1,000,000 |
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

## PG Tuning (Optimized for D32s_v6)

| Parameter | Value | Changed from Round 1 |
|-----------|-------|---------------------|
| shared_buffers | 32GB | ← was 64GB (halved: 25% of RAM) |
| effective_cache_size | 96GB | ← was 192GB (was > total RAM!) |
| work_mem | 1GB | ← was 512MB |
| maintenance_work_mem | 32GB | — |
| max_worker_processes | 32 | — |
| max_parallel_workers | 32 | — |
| max_parallel_maintenance_workers | 28 | — |
| max_parallel_workers_per_gather | 4 | — |
| effective_io_concurrency | 200 | — |
| random_page_cost | 1.1 | — |
| **wal_level** | **minimal** | ← was replica (NEW) |
| **max_wal_senders** | **0** | ← was 10 (NEW) |
| **synchronous_commit** | **off** | ← was on (NEW) |
| **full_page_writes** | **off** | ← was on (NEW) |
| max_wal_size | 4GB | — |
| wal_buffers | 64MB | — |
| checkpoint_timeout | 900 | — |
| **huge_pages** | **on** (18,000 × 2 MB = 36 GB) | ← was "try" (no effect) |
| jit | off | — |

## Index Configurations

| Name | Type | Build Params | Size | Build Time | Build Δ (vs R1) |
|------|------|-------------|------|------------|-----------------|
| hnsw_m32 | hnsw | m=32, ef_construction=256 | 3.8 GB | 268s | −20% (was 336s) |
| diskann_r32 | diskann | max_neighbors=32, l_value_ib=200 | 4.0 GB | 291s | −21% (was 370s) |
| diskann_r64 | diskann | max_neighbors=64, l_value_ib=200 | 4.2 GB | 457s | −19% (was 561s) |

## Results

| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |
|-----------|-------------|-----|-----------|--------|--------|--------|----------|
| hnsw_m32 | 10 | 1048 | 0.8945 | 0.92 | 1.34 | 1.57 | 1.80 |
| hnsw_m32 | 20 | 775 | 0.9465 | 1.27 | 1.80 | 2.20 | 2.54 |
| hnsw_m32 | 40 | 505 | 0.9781 | 1.97 | 2.71 | 2.98 | 3.34 |
| hnsw_m32 | 64 | 359 | 0.9866 | 2.79 | 3.78 | 4.01 | 4.33 |
| hnsw_m32 | 100 | 250 | 0.9918 | 4.02 | 5.41 | 5.70 | 6.01 |
| hnsw_m32 | 128 | 203 | 0.9946 | 4.97 | 6.62 | 7.00 | 7.34 |
| hnsw_m32 | 200 | 138 | 0.9971 | 7.30 | 9.71 | 10.24 | 10.72 |
| hnsw_m32 | 256 | 110 | 0.9980 | 9.18 | 12.16 | 12.85 | 13.26 |
| hnsw_m32 | 400 | 76 | 0.9985 | 13.46 | 17.52 | 18.42 | 19.27 |
| hnsw_m32 | 512 | 60 | 0.9991 | 16.94 | 21.94 | 23.17 | 23.89 |
| diskann_r32 | 10 | 851 | 0.8945 | 1.14 | 1.50 | 1.71 | 2.03 |
| diskann_r32 | 20 | 677 | 0.9299 | 1.46 | 1.84 | 2.04 | 2.46 |
| diskann_r32 | 30 | 563 | 0.9500 | 1.76 | 2.17 | 2.42 | 2.92 |
| diskann_r32 | 50 | 437 | 0.9695 | 2.29 | 2.76 | 3.01 | 3.43 |
| diskann_r32 | 75 | 330 | 0.9770 | 3.06 | 3.60 | 3.79 | 4.31 |
| diskann_r32 | 100 | 266 | 0.9824 | 3.80 | 4.51 | 4.73 | 5.66 |
| diskann_r32 | 150 | 191 | 0.9889 | 5.28 | 6.32 | 6.61 | 7.02 |
| diskann_r32 | 200 | 148 | 0.9912 | 6.85 | 8.30 | 8.65 | 9.02 |
| diskann_r32 | 300 | 96 | 0.9943 | 10.52 | 13.15 | 13.91 | 14.45 |
| diskann_r32 | 400 | 70 | 0.9950 | 14.50 | 18.61 | 19.64 | 20.48 |
| diskann_r64 | 10 | 563 | 0.9436 | 1.75 | 2.27 | 2.63 | 2.97 |
| diskann_r64 | 20 | 436 | 0.9681 | 2.27 | 2.87 | 3.25 | 3.53 |
| diskann_r64 | 30 | 353 | 0.9810 | 2.83 | 3.56 | 3.98 | 4.41 |
| diskann_r64 | 50 | 259 | 0.9888 | 3.88 | 4.88 | 5.21 | 5.55 |
| diskann_r64 | 75 | 194 | 0.9921 | 5.18 | 6.53 | 6.97 | 7.23 |
| diskann_r64 | 100 | 152 | 0.9931 | 6.60 | 8.54 | 9.10 | 9.62 |
| diskann_r64 | 150 | 102 | 0.9964 | 9.78 | 13.26 | 14.21 | 14.84 |
| diskann_r64 | 200 | 74 | 0.9971 | 13.57 | 18.69 | 20.14 | 20.92 |
| diskann_r64 | 300 | 47 | 0.9985 | 21.41 | 29.98 | 32.37 | 34.40 |
| diskann_r64 | 400 | 33 | 0.9988 | 30.64 | 43.25 | 46.52 | 50.22 |

## Round 1 → Round 3 QPS Improvement

| Algorithm | Param | R1 QPS | R3 QPS | Change |
|-----------|-------|--------|--------|--------|
| hnsw_m32 | ef=10 | 852 | 1048 | **+23%** |
| hnsw_m32 | ef=100 | 201 | 250 | **+24%** |
| hnsw_m32 | ef=256 | 88 | 110 | **+25%** |
| hnsw_m32 | ef=512 | 47 | 60 | **+28%** |
| diskann_r32 | L=10 | 728 | 851 | **+17%** |
| diskann_r32 | L=100 | 223 | 266 | **+19%** |
| diskann_r32 | L=200 | 123 | 148 | **+20%** |
| diskann_r32 | L=400 | 59 | 70 | **+19%** |
| diskann_r64 | L=10 | 468 | 563 | **+20%** |
| diskann_r64 | L=100 | 126 | 152 | **+21%** |
| diskann_r64 | L=400 | 28 | 33 | **+18%** |

## Key Tuning Changes That Drove Improvement

1. **huge_pages=on** — 18,000 × 2 MB pages pre-allocated via sysctl; eliminates TLB misses for 32 GB shared_buffers
2. **wal_level=minimal** + **synchronous_commit=off** + **full_page_writes=off** — eliminates WAL generation overhead
3. **shared_buffers 64→32 GB** — right-sized to 25% of RAM; was 50% causing memory pressure
4. **effective_cache_size 192→96 GB** — was > total RAM, misleading the query planner
5. **work_mem 512MB→1GB** — more headroom for in-memory sort/hash operations
