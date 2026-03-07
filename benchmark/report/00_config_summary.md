# Benchmark Configuration & Results Summary

**Run Date:** March 3, 2026  
**VM:** Standard_D32s_v6 (32 vCPU, 128 GB RAM, 2 TB NVMe)  
**Software:** PostgreSQL 17.7, pgvector 0.8.1, pg_diskann 0.6.3

---

## Dataset

| Parameter        | Value                                  |
|------------------|----------------------------------------|
| Name             | Cohere-Medium-1M                       |
| Description      | Cohere 1M (768-dim, Cosine)            |
| Vectors          | 1,000,000                              |
| Dimensions       | 768                                    |
| Distance Metric  | cosine                                 |
| Query Vectors    | 1,000                                  |
| Top-K            | 10                                     |
| Data Type        | VectorDBBench Cohere parquet (float32)  |

## Benchmark Parameters

| Parameter        | Value                |
|------------------|----------------------|
| Runs per Point   | 5 (median taken)     |
| Warmup Queries   | 1,000                |

## PostgreSQL Tuning (ALTER SYSTEM)

| Parameter                          | Value  |
|------------------------------------|--------|
| shared_buffers                     | 64GB   |
| effective_cache_size               | 192GB  |
| work_mem                           | 512MB  |
| max_worker_processes               | 32     |
| max_parallel_workers               | 32     |
| max_parallel_maintenance_workers   | 28     |
| max_parallel_workers_per_gather    | 4      |
| effective_io_concurrency           | 200    |
| random_page_cost                   | 1.1    |
| max_wal_size                       | 4GB    |
| wal_buffers                        | 64MB   |
| huge_pages                         | try    |
| checkpoint_timeout                 | 900    |
| maintenance_work_mem               | 32GB   |
| jit                                | off    |

## Index Configurations

### HNSW (m=32, ef_c=256)

| Parameter        | Value                                        |
|------------------|----------------------------------------------|
| Index Type       | hnsw                                         |
| Build Params     | m=32, ef_construction=256                    |
| Search GUC       | hnsw.ef_search                               |
| Sweep Values     | [10, 20, 40, 64, 100, 128, 200, 256, 400, 512] |
| Build Time       | 336.1s                                       |
| Index Size       | 3.8 GB (3,906 MB)                            |

### DiskANN (R=32, L_ib=200)

| Parameter        | Value                                        |
|------------------|----------------------------------------------|
| Index Type       | diskann                                      |
| Build Params     | max_neighbors=32, l_value_ib=200             |
| Search GUC       | diskann.l_value_is                           |
| Sweep Values     | [10, 20, 30, 50, 75, 100, 150, 200, 300, 400] |
| Build Time       | 370.3s                                       |
| Index Size       | 4.0 GB (4,096 MB)                            |

### DiskANN (R=64, L_ib=200)

| Parameter        | Value                                        |
|------------------|----------------------------------------------|
| Index Type       | diskann                                      |
| Build Params     | max_neighbors=64, l_value_ib=200             |
| Search GUC       | diskann.l_value_is                           |
| Sweep Values     | [10, 20, 30, 50, 75, 100, 150, 200, 300, 400] |
| Build Time       | 560.6s                                       |
| Index Size       | 4.2 GB (4,301 MB)                            |

## Results Summary (Median of 5 Runs)

### HNSW (m=32, ef_c=256)

| ef_search |  QPS | Recall |  P50 ms |  P95 ms |  P99 ms | P99.9 ms |
|----------:|-----:|-------:|--------:|--------:|--------:|---------:|
|        10 |  852 | 0.8937 |    1.14 |    1.67 |    1.90 |     2.30 |
|        20 |  607 | 0.9460 |    1.61 |    2.30 |    2.68 |     2.99 |
|        40 |  408 | 0.9785 |    2.44 |    3.36 |    3.66 |     3.99 |
|        64 |  291 | 0.9867 |    3.43 |    4.66 |    4.93 |     5.14 |
|       100 |  201 | 0.9919 |    4.98 |    6.76 |    7.05 |     7.35 |
|       128 |  163 | 0.9947 |    6.18 |    8.29 |    8.76 |     9.06 |
|       200 |  110 | 0.9970 |    9.24 |   12.38 |   12.99 |    13.43 |
|       256 |   88 | 0.9979 |   11.53 |   15.25 |   15.96 |    16.45 |
|       400 |   59 | 0.9984 |   17.09 |   22.29 |   23.48 |    24.20 |
|       512 |   47 | 0.9988 |   21.65 |   28.11 |   29.61 |    30.70 |

### DiskANN (R=32, L_ib=200)

| l_value_is |  QPS | Recall |  P50 ms |  P95 ms |  P99 ms | P99.9 ms |
|-----------:|-----:|-------:|--------:|--------:|--------:|---------:|
|         10 |  728 | 0.8916 |    1.34 |    1.77 |    2.02 |     2.23 |
|         20 |  571 | 0.9337 |    1.73 |    2.21 |    2.53 |     3.22 |
|         30 |  479 | 0.9528 |    2.07 |    2.56 |    2.92 |     3.37 |
|         50 |  363 | 0.9675 |    2.77 |    3.31 |    3.68 |     4.17 |
|         75 |  278 | 0.9782 |    3.64 |    4.29 |    4.60 |     5.07 |
|        100 |  223 | 0.9830 |    4.53 |    5.35 |    5.61 |     6.29 |
|        150 |  160 | 0.9886 |    6.34 |    7.52 |    7.81 |     8.32 |
|        200 |  123 | 0.9907 |    8.22 |    9.94 |   10.48 |    10.85 |
|        300 |   80 | 0.9942 |   12.58 |   15.65 |   16.31 |    17.10 |
|        400 |   59 | 0.9951 |   17.24 |   21.79 |   22.84 |    24.02 |

### DiskANN (R=64, L_ib=200)

| l_value_is |  QPS | Recall |  P50 ms |  P95 ms |  P99 ms | P99.9 ms |
|-----------:|-----:|-------:|--------:|--------:|--------:|---------:|
|         10 |  468 | 0.9421 |    2.11 |    2.74 |    3.19 |     3.66 |
|         20 |  366 | 0.9678 |    2.71 |    3.44 |    3.88 |     4.39 |
|         30 |  299 | 0.9803 |    3.33 |    4.21 |    4.59 |     5.16 |
|         50 |  218 | 0.9887 |    4.59 |    5.82 |    6.20 |     6.58 |
|         75 |  162 | 0.9917 |    6.18 |    7.86 |    8.34 |     8.63 |
|        100 |  126 | 0.9929 |    7.93 |   10.41 |   10.98 |    11.49 |
|        150 |   86 | 0.9965 |   11.65 |   15.63 |   16.79 |    17.47 |
|        200 |   63 | 0.9972 |   15.78 |   21.43 |   23.02 |    24.33 |
|        300 |   40 | 0.9985 |   25.02 |   34.34 |   37.04 |    39.51 |
|        400 |   28 | 0.9988 |   35.84 |   50.55 |   54.11 |    58.71 |

## Build Summary

| Index                    | Build Time | Index Size |
|--------------------------|------------|------------|
| HNSW (m=32, ef_c=256)   | 336.1s     | 3.8 GB     |
| DiskANN (R=32, L_ib=200)| 370.3s     | 4.0 GB     |
| DiskANN (R=64, L_ib=200)| 560.6s     | 4.2 GB     |
