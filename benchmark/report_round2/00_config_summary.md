# Benchmark Report — Round 2 (with PQ + Reranking)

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

## PG Tuning

| Parameter | Value |
|-----------|-------|
| shared_buffers | 64GB |
| effective_cache_size | 192GB |
| work_mem | 512MB |
| max_worker_processes | 32 |
| max_parallel_workers | 32 |
| max_parallel_maintenance_workers | 28 |
| max_parallel_workers_per_gather | 4 |
| effective_io_concurrency | 200 |
| random_page_cost | 1.1 |
| max_wal_size | 4GB |
| wal_buffers | 64MB |
| huge_pages | try |
| checkpoint_timeout | 900 |
| maintenance_work_mem | 32GB |
| jit | off |

## Index Configurations

| Name | Type | Build Params | Size | Build Time | Reranking |
|------|------|-------------|------|------------|----------|
| hnsw_m32 | hnsw | m=32, ef_construction=256 | 3906 MB | 336s | No |
| diskann_r32 | diskann | max_neighbors=32, l_value_ib=200 | 4080 MB | 370s | No |
| diskann_r64 | diskann | max_neighbors=64, l_value_ib=200 | 4254 MB | 561s | No |
| diskann_r32_pq | diskann | max_neighbors=32, l_value_ib=200, product_quantized='true', pq_param_num_chunks=96 | 266 MB | 360s | Yes (fetch=200) |
| diskann_r64_pq | diskann | max_neighbors=64, l_value_ib=200, product_quantized='true', pq_param_num_chunks=96 | 440 MB | 607s | Yes (fetch=200) |
| diskann_r32_pq_ib400 | diskann | max_neighbors=32, l_value_ib=400, product_quantized='true', pq_param_num_chunks=96 | 266 MB | 600s | Yes (fetch=200) |
| diskann_r32_ib400 | diskann | max_neighbors=32, l_value_ib=400 | 4080 MB | 644s | No |

## Results

| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |
|-----------|-------------|-----|-----------|--------|--------|--------|----------|
| hnsw_m32 | 10 | 852 | 0.8937 | 1.14 | 1.67 | 1.90 | 2.30 |
| hnsw_m32 | 20 | 607 | 0.9460 | 1.61 | 2.30 | 2.68 | 2.99 |
| hnsw_m32 | 40 | 408 | 0.9785 | 2.44 | 3.36 | 3.66 | 3.99 |
| hnsw_m32 | 64 | 291 | 0.9867 | 3.43 | 4.66 | 4.93 | 5.14 |
| hnsw_m32 | 100 | 201 | 0.9919 | 4.98 | 6.76 | 7.05 | 7.35 |
| hnsw_m32 | 128 | 163 | 0.9947 | 6.18 | 8.29 | 8.76 | 9.06 |
| hnsw_m32 | 200 | 110 | 0.9970 | 9.24 | 12.38 | 12.99 | 13.43 |
| hnsw_m32 | 256 | 88 | 0.9979 | 11.53 | 15.25 | 15.96 | 16.45 |
| hnsw_m32 | 400 | 59 | 0.9984 | 17.09 | 22.29 | 23.48 | 24.20 |
| hnsw_m32 | 512 | 47 | 0.9988 | 21.65 | 28.11 | 29.61 | 30.70 |
| diskann_r32 | 10 | 728 | 0.8916 | 1.34 | 1.77 | 2.02 | 2.23 |
| diskann_r32 | 20 | 571 | 0.9337 | 1.73 | 2.21 | 2.53 | 3.22 |
| diskann_r32 | 30 | 479 | 0.9528 | 2.07 | 2.56 | 2.92 | 3.37 |
| diskann_r32 | 50 | 363 | 0.9675 | 2.77 | 3.31 | 3.68 | 4.17 |
| diskann_r32 | 75 | 278 | 0.9782 | 3.64 | 4.29 | 4.60 | 5.07 |
| diskann_r32 | 100 | 223 | 0.9830 | 4.53 | 5.35 | 5.61 | 6.29 |
| diskann_r32 | 150 | 160 | 0.9886 | 6.34 | 7.52 | 7.81 | 8.32 |
| diskann_r32 | 200 | 123 | 0.9907 | 8.22 | 9.94 | 10.48 | 10.85 |
| diskann_r32 | 300 | 80 | 0.9942 | 12.58 | 15.65 | 16.31 | 17.10 |
| diskann_r32 | 400 | 59 | 0.9951 | 17.24 | 21.79 | 22.84 | 24.02 |
| diskann_r64 | 10 | 468 | 0.9421 | 2.11 | 2.74 | 3.19 | 3.66 |
| diskann_r64 | 20 | 366 | 0.9678 | 2.71 | 3.44 | 3.88 | 4.39 |
| diskann_r64 | 30 | 299 | 0.9803 | 3.33 | 4.21 | 4.59 | 5.16 |
| diskann_r64 | 50 | 218 | 0.9887 | 4.59 | 5.82 | 6.20 | 6.58 |
| diskann_r64 | 75 | 162 | 0.9917 | 6.18 | 7.86 | 8.34 | 8.63 |
| diskann_r64 | 100 | 126 | 0.9929 | 7.93 | 10.41 | 10.98 | 11.49 |
| diskann_r64 | 150 | 86 | 0.9965 | 11.65 | 15.63 | 16.79 | 17.47 |
| diskann_r64 | 200 | 63 | 0.9972 | 15.78 | 21.43 | 23.02 | 24.33 |
| diskann_r64 | 300 | 40 | 0.9985 | 25.02 | 34.34 | 37.04 | 39.51 |
| diskann_r64 | 400 | 28 | 0.9988 | 35.84 | 50.55 | 54.11 | 58.71 |
| diskann_r32_pq | 10 | 105 | 0.9919 | 9.47 | 11.40 | 11.98 | 12.41 |
| diskann_r32_pq | 20 | 97 | 0.9921 | 10.29 | 12.35 | 13.04 | 13.61 |
| diskann_r32_pq | 30 | 97 | 0.9926 | 10.38 | 12.46 | 13.10 | 13.48 |
| diskann_r32_pq | 50 | 90 | 0.9937 | 11.21 | 13.56 | 14.29 | 14.76 |
| diskann_r32_pq | 75 | 86 | 0.9953 | 11.65 | 14.30 | 15.08 | 15.75 |
| diskann_r32_pq | 100 | 77 | 0.9959 | 13.00 | 16.14 | 17.16 | 17.76 |
| diskann_r32_pq | 150 | 67 | 0.9961 | 15.04 | 19.21 | 20.39 | 21.30 |
| diskann_r32_pq | 200 | 59 | 0.9967 | 16.98 | 22.02 | 23.34 | 24.18 |
| diskann_r32_pq | 300 | 48 | 0.9974 | 20.76 | 27.65 | 29.63 | 30.96 |
| diskann_r32_pq | 400 | 39 | 0.9981 | 25.39 | 35.00 | 37.20 | 39.14 |
| diskann_r64_pq | 10 | 62 | 0.9959 | 16.11 | 21.96 | 23.96 | 25.03 |
| diskann_r64_pq | 20 | 60 | 0.9962 | 16.58 | 22.71 | 24.42 | 27.11 |
| diskann_r64_pq | 30 | 56 | 0.9967 | 17.80 | 24.65 | 26.79 | 28.14 |
| diskann_r64_pq | 50 | 50 | 0.9980 | 19.99 | 27.64 | 30.18 | 32.50 |
| diskann_r64_pq | 75 | 46 | 0.9984 | 21.91 | 30.95 | 33.93 | 35.43 |
| diskann_r64_pq | 100 | 42 | 0.9983 | 24.01 | 34.07 | 37.32 | 39.00 |
| diskann_r64_pq | 150 | 36 | 0.9985 | 27.68 | 40.42 | 44.23 | 46.32 |
| diskann_r64_pq | 200 | 31 | 0.9984 | 31.80 | 47.79 | 51.88 | 55.59 |
| diskann_r64_pq | 300 | 24 | 0.9986 | 40.63 | 62.46 | 68.54 | 72.55 |
| diskann_r64_pq | 400 | 20 | 0.9987 | 50.09 | 78.52 | 86.51 | 94.25 |
| diskann_r32_pq_ib400 | 10 | 103 | 0.9925 | 9.69 | 11.53 | 12.07 | 12.96 |
| diskann_r32_pq_ib400 | 20 | 100 | 0.9930 | 9.98 | 11.92 | 12.48 | 13.13 |
| diskann_r32_pq_ib400 | 30 | 93 | 0.9934 | 10.78 | 12.70 | 13.37 | 13.92 |
| diskann_r32_pq_ib400 | 50 | 88 | 0.9942 | 11.42 | 13.78 | 14.36 | 14.85 |
| diskann_r32_pq_ib400 | 75 | 81 | 0.9953 | 12.44 | 15.14 | 15.91 | 16.59 |
| diskann_r32_pq_ib400 | 100 | 76 | 0.9959 | 13.22 | 16.24 | 17.21 | 17.98 |
| diskann_r32_pq_ib400 | 150 | 66 | 0.9962 | 15.11 | 18.91 | 20.13 | 20.89 |
| diskann_r32_pq_ib400 | 200 | 58 | 0.9965 | 17.28 | 22.00 | 23.33 | 24.32 |
| diskann_r32_pq_ib400 | 300 | 46 | 0.9976 | 21.74 | 28.71 | 30.72 | 31.71 |
| diskann_r32_pq_ib400 | 400 | 38 | 0.9977 | 26.01 | 35.08 | 37.35 | 39.22 |
| diskann_r32_ib400 | 10 | 676 | 0.8923 | 1.43 | 1.91 | 2.19 | 2.57 |
| diskann_r32_ib400 | 20 | 546 | 0.9308 | 1.79 | 2.31 | 2.65 | 2.97 |
| diskann_r32_ib400 | 30 | 444 | 0.9497 | 2.23 | 2.81 | 3.19 | 3.62 |
| diskann_r32_ib400 | 50 | 349 | 0.9712 | 2.85 | 3.46 | 3.89 | 4.33 |
| diskann_r32_ib400 | 75 | 266 | 0.9805 | 3.79 | 4.45 | 4.79 | 5.23 |
| diskann_r32_ib400 | 100 | 214 | 0.9842 | 4.70 | 5.57 | 5.90 | 6.34 |
| diskann_r32_ib400 | 150 | 153 | 0.9911 | 6.62 | 7.79 | 8.08 | 8.73 |
| diskann_r32_ib400 | 200 | 116 | 0.9936 | 8.66 | 10.49 | 10.95 | 11.55 |
| diskann_r32_ib400 | 300 | 77 | 0.9960 | 13.11 | 16.07 | 16.81 | 17.57 |
| diskann_r32_ib400 | 400 | 56 | 0.9970 | 18.06 | 22.59 | 23.59 | 24.52 |