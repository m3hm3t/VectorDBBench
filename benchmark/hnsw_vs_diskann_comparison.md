# HNSW vs DiskANN Performance Comparison (Apple-to-Apple)

**Date:** 2025-07-16 (updated 2026-04-10)
**VM:** Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM), 20.213.73.125
**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)
**PostgreSQL 17.7, pgvector 0.8.1 (AVX-512), pg_diskann 0.7.1**
**shared_buffers=32GB, huge_pages=ON, jit=OFF, effective_cache_size=96GB**
**Benchmark:** 5 runs/point (median), 1000 warmup, 1000 timed queries (serial), 30s per concurrency level

All data collected on the same VM with the same PostgreSQL configuration.

**Data sources:**
- HNSW: `benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json`
- DiskANN baseline: `benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json`
- DiskANN perf_opt_2: `benchmark/results_perf_opt_2/cohere_medium_1m/benchmark_results.json`
- DiskANN perf_opt_3: `benchmark/results_perf_opt_3/cohere_medium_1m/benchmark_results.json`

---

## Index Build Summary

| Index | Build Time | Index Size |
|-------|-----------|------------|
| HNSW M=32 (ef_construction=256) | 254.9s | 3,906 MB |
| DiskANN R=32 baseline (L=200) | 292.5s | 4,080 MB |
| DiskANN R=64 baseline (L=200) | 465.2s | 4,254 MB |
| DiskANN R=32 perf_opt_2 (L=200) | 529.2s | 4,080 MB |
| DiskANN R=32 perf_opt_3 (L=200) | 644.6s | 3,906 MB |

HNSW builds 15% faster and uses 4% less disk than DiskANN R=32 baseline. perf_opt_3 has the same index size as HNSW (co-located page layout) but the longest build time (2.2x baseline).

---

## 1. Serial QPS at Matched Recall

Values are interpolated at each recall checkpoint. "H/DA32" is the HNSW-to-DiskANN-R32 speedup ratio.

| Recall | HNSW M=32 | DA R=32 | DA R=64 | Opt2 R=32 | Opt3 R=32 | H / DA R32 | H / Opt3 | Opt2 / DA | Opt3 / DA |
|-------:|----------:|--------:|--------:|----------:|----------:|-----------:|---------:|----------:|----------:|
| 0.900 | 1,159 | 781 | -- | 946 | 949 | 1.48x | 1.22x | 1.21x | 1.22x |
| 0.930 | 961 | 644 | -- | 794 | 800 | 1.49x | 1.20x | 1.23x | 1.24x |
| 0.950 | 818 | 530 | 517 | 664 | 693 | 1.54x | 1.18x | 1.25x | 1.31x |
| 0.970 | 649 | 386 | 422 | 486 | 516 | 1.68x | 1.26x | 1.26x | 1.34x |
| 0.980 | 544 | 296 | 356 | 342 | 377 | 1.84x | 1.44x | 1.16x | 1.27x |
| 0.985 | 458 | 236 | 306 | 258 | 281 | 1.94x | 1.63x | 1.10x | 1.19x |
| 0.990 | 349 | 166 | 237 | 188 | 191 | 2.10x | 1.83x | 1.13x | 1.15x |
| 0.993 | 271 | 118 | 155 | 141 | 138 | 2.30x | 1.96x | 1.20x | 1.17x |
| 0.995 | 216 | 75 | 119 | 91 | 97 | 2.88x | 2.24x | 1.21x | 1.29x |

**Key findings:**
- HNSW is 1.5x faster than DiskANN baseline at moderate recall (0.90-0.95), growing to 2.1-2.9x at high recall (0.99-0.995).
- **Opt3 vs baseline:** 15-34% faster at recall 0.90-0.97, narrowing to 15-29% at 0.99-0.995.
- **Opt3 vs opt2:** Very similar serial QPS. Opt3 edges ahead at mid-recall (0.95: 693 vs 664, +4%), but they converge at high recall (0.99: 191 vs 188).
- Even with opt3, HNSW remains 1.2-2.2x faster across the board.

---

## 2. Serial P99 Latency at Matched Recall

Lower is better. "H/DA32" < 1.0 means HNSW has lower (better) latency.

| Recall | HNSW M=32 | DA R=32 | DA R=64 | Opt2 R=32 | Opt3 R=32 | H / DA R32 |
|-------:|----------:|--------:|--------:|----------:|----------:|-----------:|
| 0.900 | 1.38 ms | 1.95 ms | -- | 1.50 ms | 1.50 ms | 0.71x |
| 0.930 | 1.61 ms | 2.33 ms | -- | 1.74 ms | 1.77 ms | 0.69x |
| 0.950 | 1.86 ms | 2.69 ms | 2.84 ms | 2.08 ms | 2.08 ms | 0.69x |
| 0.970 | 2.32 ms | 3.45 ms | 3.39 ms | 2.71 ms | 2.61 ms | 0.67x |
| 0.980 | 2.68 ms | 4.32 ms | 4.01 ms | 3.76 ms | 3.40 ms | 0.62x |
| 0.985 | 3.09 ms | 5.49 ms | 4.65 ms | 5.09 ms | 4.65 ms | 0.56x |
| 0.990 | 4.07 ms | 7.73 ms | 5.79 ms | 7.03 ms | 6.93 ms | 0.53x |
| 0.993 | 5.11 ms | 11.67 ms | 9.08 ms | 10.14 ms | 10.36 ms | 0.44x |
| 0.995 | 6.44 ms | 18.53 ms | 12.55 ms | 15.99 ms | 15.06 ms | 0.35x |

**Key findings:**
- HNSW P99 latency is 29-65% lower than DiskANN R=32 across all recall levels.
- At 0.995 recall, HNSW P99 is 6.4 ms vs. DiskANN baseline's 18.5 ms (2.9x lower).
- **Opt3 P99 is slightly better than opt2** at mid-to-high recall (e.g., 0.98: 3.40 ms vs 3.76 ms; 0.995: 15.06 ms vs 15.99 ms), likely due to the co-located page layout improving cache locality.
- DiskANN R=64 narrows the gap somewhat but is still 1.5-1.9x worse than HNSW at high recall.

---

## 3. Concurrent QPS at Matched Recall (C=32)

| Recall | HNSW M=32 | DA R=32 | DA R=64 | Opt2 R=32 | Opt3 R=32 | H / DA R32 | H / Opt3 |
|-------:|----------:|--------:|--------:|----------:|----------:|-----------:|---------:|
| 0.900 | 12,012 | 10,323 | -- | 11,247 | 11,033 | 1.16x | 1.09x |
| 0.930 | 11,851 | 10,351 | -- | 10,973 | 10,804 | 1.14x | 1.10x |
| 0.950 | 11,651 | 9,645 | 9,492 | 10,456 | 10,632 | 1.21x | 1.10x |
| 0.970 | 11,252 | 7,581 | 8,216 | 8,286 | 9,178 | 1.48x | 1.23x |
| 0.980 | 10,777 | 6,451 | 7,270 | 6,573 | 7,229 | 1.67x | 1.49x |
| 0.985 | 10,081 | 5,460 | 6,577 | 5,319 | 5,888 | 1.85x | 1.71x |
| 0.990 | 8,369 | 4,063 | 5,584 | 4,027 | 4,275 | 2.06x | 1.96x |
| 0.993 | 6,748 | 2,813 | 3,706 | 2,993 | 2,994 | 2.40x | 2.25x |
| 0.995 | 5,442 | 1,756 | 2,819 | 1,847 | 2,033 | 3.10x | 2.68x |

**Key findings:**
- Under concurrency, HNSW's advantage is even more pronounced: 2.06x at 0.99, 3.10x at 0.995.
- **Opt3 shows meaningful concurrent improvement over opt2**, especially at mid-recall (0.97: 9,178 vs 8,286, +11%; 0.98: 7,229 vs 6,573, +10%). The co-located page layout benefits concurrent access patterns more than serial.
- At 0.995, opt3 delivers 2,033 QPS vs opt2's 1,847 (+10%), but HNSW still leads at 5,442 (2.68x).

---

## 4. Concurrent P99 Latency (C=32) at Matched Recall

| Recall | HNSW M=32 | DA R=32 | DA R=64 | Opt2 R=32 | Opt3 R=32 |
|-------:|----------:|--------:|--------:|----------:|----------:|
| 0.900 | 8.02 ms | 8.73 ms | -- | 7.75 ms | 8.18 ms |
| 0.930 | 7.64 ms | 7.93 ms | -- | 7.38 ms | 7.80 ms |
| 0.950 | 7.31 ms | 7.56 ms | 7.83 ms | 6.99 ms | 7.19 ms |
| 0.970 | 6.82 ms | 9.02 ms | 8.54 ms | 8.39 ms | 7.63 ms |
| 0.980 | 6.75 ms | 10.00 ms | 9.35 ms | 10.25 ms | 9.26 ms |
| 0.985 | 7.02 ms | 11.02 ms | 10.04 ms | 12.02 ms | 10.74 ms |
| 0.990 | 8.17 ms | 13.37 ms | 11.12 ms | 14.50 ms | 13.15 ms |
| 0.993 | 9.64 ms | 18.65 ms | 14.74 ms | 19.15 ms | 18.39 ms |
| 0.995 | 11.66 ms | 29.03 ms | 19.56 ms | 28.65 ms | 26.12 ms |

**Key findings:**
- Concurrent P99 follows the same pattern. At 0.995 recall, HNSW P99 is 11.7 ms while DiskANN R=32 baseline is 29.0 ms (2.5x higher).
- **Opt3 has consistently better concurrent P99 than opt2** (e.g., 0.98: 9.26 ms vs 10.25 ms; 0.995: 26.12 ms vs 28.65 ms), confirming the co-located page layout helps tail latency under concurrent load.

---

## 5. Concurrency Scaling at 0.99 Recall

| Concurrency | HNSW M=32 | DA R=32 | Opt2 R=32 | Opt3 R=32 | H / DA R32 |
|------------:|----------:|--------:|----------:|----------:|-----------:|
| 1 | 343 | 167 | 184 | 188 | 2.05x |
| 4 | 1,162 | 640 | 713 | 719 | 1.82x |
| 8 | 2,411 | 1,295 | 1,375 | 1,407 | 1.86x |
| 16 | 4,651 | 2,520 | 2,683 | 2,729 | 1.85x |
| 32 | 8,369 | 4,063 | 4,027 | 4,275 | 2.06x |

Both algorithms scale linearly with concurrency. The HNSW/DiskANN ratio stays consistent at 1.8-2.1x across all concurrency levels, indicating the advantage is algorithmic (per-query efficiency) rather than concurrency-related. Opt3 tracks slightly ahead of opt2 at every concurrency level (+2-6%).

---

## 6. DiskANN R=64 vs R=32

DiskANN R=64 consistently outperforms R=32 at high recall:
- At 0.99 recall: R=64 delivers 237 serial QPS vs. R=32's 166 (1.43x faster)
- At 0.995 recall: R=64 delivers 119 serial QPS vs. R=32's 75 (1.59x faster)
- P99 at 0.995: R=64 is 12.6 ms vs. R=32's 18.5 ms (32% lower latency)

However, R=64 still trails HNSW at every recall level, and costs 59% longer build time (465s vs. 293s).

---

## 7. DiskANN Optimization Summary (vs Baseline R=32)

| Metric | Opt2 at R@0.95 | Opt3 at R@0.95 | Opt2 at R@0.99 | Opt3 at R@0.99 | Opt2 at R@0.995 | Opt3 at R@0.995 |
|--------|---------------|---------------|---------------|---------------|----------------|----------------|
| Serial QPS | +25% | +31% | +13% | +15% | +21% | +29% |
| Serial P99 | -23% | -23% | -9% | -10% | -14% | -19% |
| Conc QPS C=32 | +8% | +10% | -1% | +5% | +5% | +16% |
| Conc P99 C=32 | -8% | -5% | +8% | -2% | -1% | -10% |

**Opt2** (prealloc_neigh + batch_loop_prefetch + cache-diskann-index-across-scans): Strong serial improvement (+13-25%), modest concurrent gains.

**Opt3** (opt2 + co-located page layout): Similar serial throughput to opt2, but better under concurrency. The co-located layout improves cache locality with concurrent access, yielding lower P99 tail latencies (e.g., 9.26 ms vs 10.25 ms at 0.98 recall C=32) and higher throughput at mid-recall.

---

## 8. Quick-Reference Summary (Actual Measured Data Points)

Rows use actual measured data at the closest parameter match (not interpolated). Recall shown is the average of HNSW and DiskANN recall at those parameters.

### Serial (Single Connection)

| Recall | HNSW | QPS | DiskANN R32 | QPS | HNSW adv | With opt2 | With opt3 | Residual gap (opt3) |
|-------:|------|----:|-------------|----:|---------:|----------:|----------:|--------------------:|
| 0.894 | ef=10 | 1,177 | sv=10 | 826 | 1.42x | 976 (+18.1%) | 980 (+18.6%) | 1.20x |
| 0.945 | ef=20 | 871 | sv=30 | 555 | 1.57x | 672 (+21.1%) | 672 (+21.1%) | 1.30x |
| 0.972 | ef=40 | 583 | sv=50 | 422 | 1.38x | 516 (+22.1%) | 511 (+21.1%) | 1.14x |
| 0.982 | ef=64 | 420 | sv=75 | 325 | 1.29x | 393 (+20.9%) | 397 (+22.0%) | 1.06x |
| 0.990 | ef=100 | 290 | sv=150 | 185 | 1.57x | 226 (+22.0%) | 226 (+22.2%) | 1.28x |
| 0.993 | ef=128 | 232 | sv=200 | 144 | 1.61x | 175 (+21.8%) | 175 (+21.5%) | 1.33x |
| 0.996 | ef=200 | 159 | sv=300 | 93 | 1.70x | 115 (+22.9%) | 114 (+21.7%) | 1.40x |

### Concurrent (C=32)

| Recall | HNSW | QPS | DiskANN R32 | QPS | HNSW adv | With opt2 | With opt3 | Residual gap (opt3) |
|-------:|------|----:|-------------|----:|---------:|----------:|----------:|--------------------:|
| 0.894 | ef=10 | 12,027 | sv=10 | 10,295 | 1.17x | 11,301 (+9.8%) | 11,079 (+7.6%) | 1.09x |
| 0.945 | ef=20 | 11,777 | sv=30 | 10,030 | 1.17x | 10,558 (+5.3%) | 10,598 (+5.7%) | 1.11x |
| 0.972 | ef=40 | 11,098 | sv=50 | 7,966 | 1.39x | 8,641 (+8.5%) | 9,134 (+14.7%) | 1.21x |
| 0.982 | ef=64 | 9,775 | sv=75 | 6,936 | 1.41x | 7,177 (+3.5%) | 7,517 (+8.4%) | 1.30x |
| 0.990 | ef=100 | 7,215 | sv=150 | 4,611 | 1.56x | 4,792 (+3.9%) | 5,169 (+12.1%) | 1.40x |
| 0.993 | ef=128 | 5,813 | sv=200 | 3,435 | 1.69x | 3,772 (+9.8%) | 3,872 (+12.7%) | 1.50x |
| 0.996 | ef=200 | 4,080 | sv=300 | 2,234 | 1.83x | 2,408 (+7.8%) | 2,408 (+7.8%) | 1.69x |

### Reading the tables

- **HNSW adv** = HNSW QPS / DiskANN baseline QPS (how much faster HNSW is)
- **With opt2/opt3** = DiskANN QPS after optimization, with (% improvement over baseline)
- **Residual gap** = HNSW QPS / opt3 QPS (remaining HNSW advantage after all DiskANN optimizations)

### Key takeaways

- **Serial:** HNSW advantage over DiskANN baseline ranges from 1.29x (R@0.98) to 1.70x (R@0.996). With opt2/opt3 (+18-23% over baseline), the residual gap narrows to 1.06-1.40x. At R@0.98, opt3 nearly closes the gap (1.06x).
- **Concurrent:** HNSW advantage over baseline ranges from 1.17x (R@0.89-0.94) to 1.83x (R@0.996). Opt3 provides up to +14.7% concurrent improvement over baseline (vs opt2's +8.5%), reducing the residual gap to 1.09-1.69x.
- **Opt3 concurrent edge:** The co-located page layout in opt3 helps concurrent throughput more than serial (e.g., +14.7% vs +21.1% serial at R@0.97). The benefit is most visible at mid-recall under concurrency.
- The gap still widens at higher recall because DiskANN requires disproportionately more work (higher search_list_size) to push recall above 0.99.

---

## 9. Overall Conclusions

- **DiskANN baseline** trails HNSW by 1.3-1.7x (serial) and 1.2-1.8x (concurrent C=32) using optimistic parameter matching.
- **Opt2** improves DiskANN serial QPS by ~18-23% over baseline. HNSW residual advantage: 1.06-1.40x serial, 1.09-1.69x concurrent.
- **Opt3** matches opt2 on serial throughput but adds up to +15% concurrent improvement over baseline (vs opt2's +10%). The co-located page layout primarily helps concurrent throughput and P99 tail latency. At R@0.98, opt3 nearly matches HNSW serial (1.06x residual gap).
- **DiskANN R=64** partially closes the gap but still trails HNSW, with a 59% longer build time.

DiskANN's primary advantage, disk-based search for datasets that exceed RAM, is not exercised in this 1M-vector benchmark where both indexes fit entirely in shared_buffers (32 GB). A larger dataset that forces disk I/O would be needed to evaluate DiskANN's intended use case.
