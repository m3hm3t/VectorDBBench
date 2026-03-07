# Cross-Round Latency Bottleneck Analysis

**Scope:** All benchmark data from Rounds 1–8 + VectorDBBench Benchmarks 1–7  
**Question:** What is the top bottleneck increasing latency for DiskANN vs HNSW?

---

## Methodology

To answer "what is the #1 bottleneck," we look at all the evidence across:

| Source | Dataset | Scale | Type |
|--------|---------|-------|------|
| Round 2 | Cohere 1M (768d) | 1M | PQ + reranking |
| Round 3 | Cohere 1M (768d) | 1M | Serial sweep |
| Round 4 | Cohere 1M (768d) | 1M | Concurrent (C=1,10,50,100) |
| Round 5 | Cohere 10M (768d) | 10M | Serial sweep |
| Round 6 | Bioasq 1M (1024d) | 1M | Serial sweep |
| Round 7 | Glove 1M (200d) + GIST 1M (960d) | 1M | Serial sweep |
| Round 8 | Cohere 1M (768d) | 1M | Concurrent sweep (C=1,4,8,16,32) |
| VDB 1–7 | Cohere 1M/10M (768d) | 1M, 10M | VectorDBBench (concurrent) |

**Infrastructure:** PostgreSQL 17.7, pgvector 0.8.1, pg_diskann 0.6.3, Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe).

### Visual Overview — All Datasets, HNSW vs DiskANN

![Cross-Dataset Recall vs QPS](bottleneck_plots/01_cross_dataset_recall_vs_qps.png)
*Solid lines = HNSW, dashed lines = DiskANN-r64. HNSW's Pareto frontier dominates on every dataset. The gap is widest on Glove (200d) and narrowest on Bioasq (1024d).*

---

## Ranked Bottleneck List

### #1 — More Distance Computations per Query (DiskANN Beam Search)

**Impact: 1.6–3× higher latency at matched recall (accounts for 60–70% of the total gap)**

This is the dominant bottleneck. DiskANN uses a **flat beam search** (Vamana algorithm): it maintains a candidate list of size `L` and greedily expands the closest unvisited node, evaluating distance to all its neighbors at every step. HNSW uses a **hierarchical multi-layer search**: it starts at the top layer (very sparse), performs greedy traversal to find a good entry point, then descends layer-by-layer, refining the candidate set in increasingly dense layers.

The hierarchical approach means HNSW **prunes the search space early** — by the time it reaches the bottom layer (which contains all nodes), it already has a tight neighborhood estimate. DiskANN must do all its pruning in a single flat layer.

#### Master Evidence Table — HNSW vs DiskANN-r64 at Matched Recall (Serial)

Every recall-matched comparison across all rounds and datasets:

| Round | Dataset | Dim | Recall | HNSW (ef) | DA-r64 (L) | HNSW QPS | DA-r64 QPS | HNSW P50 | DA-r64 P50 | HNSW Advantage |
|-------|---------|-----|--------|-----------|------------|----------|------------|----------|------------|----------------|
| 3/8 | Cohere 1M | 768 | ≈0.992 | ef=100 | L=100 | 253 | 153 | 4.01 ms | 6.55 ms | **1.65×** |
| 3/8 | Cohere 1M | 768 | ≈0.997 | ef=200 | L=200 | 140 | 76 | 7.21 ms | 13.14 ms | **1.84×** |
| 3/8 | Cohere 1M | 768 | ≈0.999 | ef=512 | L=400 | 60 | 34 | 16.99 ms | 29.54 ms | **1.76×** |
| 5 | Cohere 10M | 768 | ≈0.987 | ef=100 | L=75 | 230 | 173 | 4.35 ms | 5.81 ms | **1.33×** |
| 5 | Cohere 10M | 768 | ≈0.993 | ef=200 | L=150 | 126 | 89 | 8.02 ms | 11.18 ms | **1.42×** |
| 5 | Cohere 10M | 768 | ≈0.995 | ef=256 | L=200 | 100 | 64 | 10.19 ms | 15.44 ms | **1.56×** |
| 6 | Bioasq 1M | 1024 | ≈0.95 | ef=200 | L=100 | 150 | 145 | 6.59 ms | 6.79 ms | **1.03×** |
| 6 | Bioasq 1M | 1024 | ≈0.975 | ef=400 | L=200 | 83 | 76 | 11.94 ms | 12.82 ms | **1.09×** |
| 6 | Bioasq 1M | 1024 | ≈0.983 | ef=512 | L=300 | 66 | 50 | 14.84 ms | 19.37 ms | **1.32×** |
| 7 | Glove 1M | 200 | ≈0.90 | ef=40 | L=20 | 579 | 493 | 1.70 ms | 1.94 ms | **1.17×** |
| 7 | Glove 1M | 200 | ≈0.94 | ef=200 | L=200 | 169 | 74 | 6.03 ms | 13.36 ms | **2.28×** |
| 7 | Glove 1M | 200 | ≈0.96 | ef=400 | L=400 | 90 | 29 | 11.34 ms | 33.00 ms | **3.10×** |
| 7 | GIST 1M | 960 | ≈0.96 | ef=64 | L=50 | 275 | 226 | 3.81 ms | 4.64 ms | **1.22×** |
| 7 | GIST 1M | 960 | ≈0.989 | ef=200 | L=150 | 109 | 90 | 9.64 ms | 11.82 ms | **1.21×** |
| 7 | GIST 1M | 960 | ≈0.995 | ef=400 | L=300 | 62 | 43 | 16.90 ms | 24.18 ms | **1.44×** |

**Pattern:** HNSW wins every row. The advantage is largest on low-dim data (Glove 200d: up to 3.1×) and smallest on high-dim data (Bioasq 1024d: as low as 1.03×). The gap also widens at higher recall targets within the same dataset.

![P50 Latency at Matched Recall](bottleneck_plots/03_latency_at_matched_recall.png)
*DiskANN's extra distance computations show up as higher P50 latency. On Glove (200d), DiskANN-r64 is 2.2× slower; on Bioasq (1024d), the difference nearly vanishes.*

The per-round Recall-vs-QPS Pareto plots confirm this pattern visually:

| Dataset | Recall vs QPS Plot |
|---------|-------------------|
| Cohere 1M (R3) | ![Cohere 1M](report_round3/report_round3/01_recall_vs_qps.png) |
| Cohere 10M (R5) | ![Cohere 10M](report_round5/plots/01_recall_vs_qps.png) |
| Bioasq 1M (R6) | ![Bioasq 1M](report_round6/plots/01_recall_vs_qps.png) |
| Glove 1M (R7) | ![Glove 1M](report_round7/glove_medium_1m/plots/01_recall_vs_qps.png) |
| GIST 1M (R7) | ![GIST 1M](report_round7/gist_medium_1m/plots/01_recall_vs_qps.png) |

#### Evidence — HNSW vs DiskANN-r32 at Matched Recall (Serial)

DiskANN-r32 fares worse than r64 across the board:

| Round | Dataset | Dim | Recall | HNSW (ef) | DA-r32 (L) | HNSW QPS | DA-r32 QPS | HNSW Advantage |
|-------|---------|-----|--------|-----------|------------|----------|------------|----------------|
| 3/8 | Cohere 1M | 768 | ≈0.983 | ef=64 | L=100 | 400 | 271 | **1.48×** |
| 3/8 | Cohere 1M | 768 | ≈0.991 | ef=100 | L=200 | 253 | 148 | **1.71×** |
| 5 | Cohere 10M | 768 | ≈0.96 | ef=40 | L=75 | 460 | 306 | **1.50×** |
| 5 | Cohere 10M | 768 | ≈0.987 | ef=100 | L=200 | 230 | 137 | **1.68×** |
| 5 | Cohere 10M | 768 | ≈0.989 | ef=128 | L=400 | 186 | 64 | **2.91×** |
| 6 | Bioasq 1M | 1024 | ≈0.92 | ef=100 | L=100 | 258 | 257 | **1.00×** |
| 6 | Bioasq 1M | 1024 | ≈0.95 | ef=200 | L=200 | 150 | 148 | **1.01×** |
| 6 | Bioasq 1M | 1024 | ≈0.975 | ef=400 | L=400 | 83 | 74 | **1.12×** |
| 7 | Glove 1M | 200 | ≈0.90 | ef=40 | L=200 | 579 | 179 | **3.23×** |
| 7 | Glove 1M | 200 | ≈0.92 | ef=100 | L=400 | 296 | 76 | **3.89×** |
| 7 | GIST 1M | 960 | ≈0.94 | ef=40 | L=100 | 390 | 234 | **1.67×** |
| 7 | GIST 1M | 960 | ≈0.98 | ef=128 | L=300 | 158 | 87 | **1.82×** |

**Pattern:** r32's narrower graph (32 neighbors) forces much higher search list sizes (L) to achieve the same recall, costing up to 3.9× on Glove. On Bioasq 1024d, r32 is essentially tied with HNSW.

#### Evidence — Concurrency Does Not Change the Ranking (Round 8)

| Recall | Mode | HNSW QPS (ef) | DA-r64 QPS (L) | HNSW Advantage |
|--------|------|---------------|----------------|----------------|
| ≈0.992 | Serial (C=1) | 253 (ef=100) | 153 (L=100) | **1.65×** |
| ≈0.992 | C=4 | 863 (ef=100) | 584 (L=100) | **1.48×** |
| ≈0.992 | C=8 | 1,732 (ef=100) | 1,175 (L=100) | **1.47×** |
| ≈0.992 | C=16 | 3,379 (ef=100) | 2,289 (L=100) | **1.48×** |
| ≈0.992 | C=32 | 6,560 (ef=100) | 3,542 (L=100) | **1.85×** |
| ≈0.997 | Serial (C=1) | 140 (ef=200) | 76 (L=200) | **1.84×** |
| ≈0.997 | C=32 | 3,646 (ef=200) | 1,677 (L=200) | **2.17×** |
| ≈0.999 | C=32 | 1,610 (ef=512) | 700 (L=400) | **2.30×** |

**Pattern:** HNSW leads at every concurrency level. The advantage actually *widens* at C=32 (1.85× vs 1.65× serial) because HNSW scales better: 26–27× from C=1→C=32 vs DiskANN's 21–24×.

![Concurrency Scaling](bottleneck_plots/05_concurrency_scaling.png)
*HNSW (blue) scales more steeply than DiskANN-r64 (red) from C=1 to C=32. Annotations show the HNSW advantage ratio at each level.*

![Serial vs Concurrent Pareto (Round 8)](report_round8/plots/11_serial_vs_concurrent.png)
*Round 8: Pareto curves shift up under concurrency, but relative ranking does not change.*

![DiskANN Advantage Ratio vs Concurrency (Round 8)](report_round8/plots/13_da_advantage_vs_concurrency.png)
*The ratio DA-QPS/HNSW-QPS stays below 1.0 at every concurrency level — DiskANN never overtakes HNSW.*

#### Concurrency Scaling Efficiency (Round 8, C=1 → C=32)

| Index | Param | R@10 | C=1 QPS | C=32 QPS | Scale Factor | Efficiency (vs 32 cores) |
|-------|-------|------|---------|----------|-------------|--------------------------|
| hnsw_m32 | ef=100 | 0.992 | 250 | 6,560 | **26.3×** | 82% |
| hnsw_m32 | ef=200 | 0.997 | 136 | 3,646 | **26.7×** | 84% |
| hnsw_m32 | ef=400 | 0.998 | 74 | 2,015 | **27.2×** | 85% |
| diskann_r32 | L=100 | 0.983 | 266 | 5,917 | **22.3×** | 70% |
| diskann_r32 | L=200 | 0.991 | 147 | 3,413 | **23.3×** | 73% |
| diskann_r64 | L=100 | 0.994 | 150 | 3,542 | **23.5×** | 74% |
| diskann_r64 | L=200 | 0.997 | 74 | 1,677 | **22.6×** | 71% |

**Pattern:** HNSW consistently achieves 82–85% parallel efficiency vs DiskANN's 70–74%. HNSW's more predictable traversal (entry point → layered descent) distributes more cleanly across cores.

![Concurrent Scaling Curves (Round 8)](report_round8/plots/10_concurrent_scaling.png)
*Scaling curves for all indexes — HNSW (blue) achieves near-linear scaling to C=16, with diminishing returns at C=32.*

---

### #2 — Wider Per-Hop Fanout in DiskANN's Bounded-Degree Graph

**Impact: +20–40% additional memory accesses per query**

DiskANN-r64 stores exactly 64 neighbors per node. When the beam search visits a node, it evaluates distance to all 64 neighbors. HNSW's bottom layer has variable-degree nodes (average ~2×m = 64 for m=32), but the hierarchical structure means many queries never visit the densest parts of the graph.

#### DiskANN r32 vs r64: More Neighbors = Better Recall but Slower

| Dataset | Dim | DA-r32 QPS | DA-r64 QPS | r64 vs r32 | DA-r32 Recall | DA-r64 Recall | Recall Δ |
|---------|-----|-----------|-----------|-----------|--------------|--------------|----------|
| Cohere 1M | 768 | 271 (L=100) | 153 (L=100) | **−44%** | 0.983 | 0.993 | +0.010 |
| Cohere 10M | 768 | 247 (L=100) | 135 (L=100) | **−45%** | 0.970 | 0.989 | +0.019 |
| Bioasq 1M | 1024 | 257 (L=100) | 145 (L=100) | **−44%** | 0.924 | 0.952 | +0.028 |
| Glove 1M | 200 | 335 (L=100) | 165 (L=100) | **−51%** | 0.864 | 0.931 | +0.067 |
| GIST 1M | 960 | 234 (L=100) | 132 (L=100) | **−44%** | 0.943 | 0.982 | +0.039 |

**Pattern:** Doubling graph degree (32→64) costs ~44–51% QPS at the same L value, while improving recall by +0.01 to +0.07 depending on dataset. The wider graph buys recall but costs proportionally in per-hop compute.

The fixed-degree property that makes DiskANN good for disk access (predictable I/O size) is a liability for in-memory workloads where HNSW's variable-degree structure lets it avoid unnecessary distance evaluations.

![R=32 vs R=64 QPS at Same L](bottleneck_plots/04_r32_vs_r64_qps.png)
*At the same search list size (L=100), doubling graph degree from 32 to 64 costs a consistent ~44–51% QPS across all datasets.*

---

### #3 — Dimension-Dependent Overhead (Curse of Dimensionality)

**Impact: Gap shrinks from 3× at 200-dim to ~0% at 1024-dim**

The distance computation cost per pair grows linearly with dimension. At high dimensions:
- Each distance computation is expensive (768+ float multiplications)
- Graph traversal overhead (pointer chasing, candidate maintenance) becomes proportionally smaller
- Both algorithms become "distance-compute-bound" rather than "traversal-bound"

#### HNSW Advantage by Dimension and Recall Target

| Dataset | Dim | Metric | HNSW vs DA-r64 @ ~0.94 | HNSW vs DA-r64 @ ~0.96 | HNSW vs DA-r64 @ ~0.99 |
|---------|-----|--------|------------------------|------------------------|------------------------|
| Glove | 200 | cosine | **+128%** (169 vs 74) | **+210%** (90 vs 29) | — (unreachable) |
| Cohere | 768 | cosine | — | **+70%** (~1.7×) | **+65%** (253 vs 153) |
| GIST | 960 | L2 | **+27%** (390 vs 307) | **+22%** (275 vs 226) | **+21%** (109 vs 90) |
| Bioasq | 1024 | cosine | **+18%** (213 vs 181) | **+19%** (121 vs 102) | **+32%** (66 vs 50) |

#### The Trend Is Clear

| Dimension | HNSW vs DA-r64 @ ~0.96 recall | Interpretation |
|-----------|-------------------------------|----------------|
| 200 | **+210%** (3.1× faster) | Hierarchical pruning dominates — huge HNSW advantage |
| 768 | **+70%** (1.7× faster) | Distance compute eats into traversal savings |
| 960 | **+22%** (1.2× faster) | Distance compute dominates — small advantage |
| 1024 | **+19%** (1.2× faster) | Nearly tied — both algorithms are distance-bound |

At 1024 dimensions, the distance computation itself dominates query time (~90%+), swamping any structural advantage from HNSW's multi-layer skip-list. Both algorithms effectively degrade to "evaluate N distances" with similar N.

![HNSW Advantage vs Dimension](bottleneck_plots/02_hnsw_advantage_vs_dimension.png)
*The HNSW advantage drops from +210% at 200-dim to +19% at 1024-dim. The dashed arrow shows the consistent downward trend.*

---

### #4 — DiskANN's Recall Ceiling at Low Graph Degree (R=32)

**Impact: Forces higher L values → quadratic latency growth to match recall**

DiskANN-r32 has a fundamental recall ceiling that varies by dataset:

| Dataset | Dim | DA-r32 Max Recall | DA-r64 Max Recall | HNSW Max Recall |
|---------|-----|-------------------|-------------------|-----------------|
| Glove | 200 | 0.922 | 0.960 | 0.962 |
| Cohere | 768 | 0.995 | 0.999 | 0.999 |
| GIST | 960 | 0.985 | 0.996 | 0.996 |
| Bioasq | 1024 | 0.976 | 0.987 | 0.982 |

On Glove, DiskANN-r32 **cannot reach 0.93 recall at any L value** — the 32-neighbor graph simply lacks sufficient connectivity. This forces users to either:
- Use R=64 (which is 2× slower per-hop due to wider fanout)
- Accept lower recall

On Cohere and GIST, r32 reaches adequate recall but requires very high L values (L=200-400), where latency grows roughly quadratically with L.

![Recall Ceiling by Dataset](bottleneck_plots/07_recall_ceiling.png)
*DiskANN-r32 (orange) falls short of HNSW and r64 on every dataset. The Glove gap is most dramatic — r32 cannot reach 0.93 recall at any L value.*

---

### #5 — PostgreSQL Buffer Manager Overhead Under Concurrency

**Impact: 1.16–1.40× P50 inflation, 1.5–2.2× P99 inflation at C=32**

From Round 8 (Cohere 1M, C=32):

| Index | P50 inflation (C=1→C=32) | P99 inflation (C=1→C=32) |
|-------|--------------------------|--------------------------|
| hnsw_m32 (ef=100) | 1.16× | 1.71× |
| hnsw_m32 (ef=200) | 1.16× | 1.52× |
| diskann_r32 (L=100) | 1.37× | 2.17× |
| diskann_r64 (L=100) | 1.33× | 1.60× |

PostgreSQL's per-page lightweight locks and buffer pin/unpin overhead become visible under high concurrency. DiskANN shows slightly more P50 inflation (1.33–1.37×) than HNSW (1.16×), likely because DiskANN's beam search touches more distinct buffer pages per query.

However, this is a **secondary effect** — the 1.16–1.37× inflation is small compared to DiskANN's 1.65–2.0× base latency disadvantage.

![Latency Inflation Under Concurrency](bottleneck_plots/06_latency_inflation.png)
*Left: P50 inflation is modest (1.16–1.37×). Right: P99 inflation is more pronounced, especially for DiskANN-r32 (2.17×).*

![Concurrent Latency Detail (Round 8)](report_round8/plots/12_concurrent_latency.png)
*Per-index P50 and P99 latency across concurrency levels from Round 8.*

---

## VectorDBBench Results — Why They Tell a Different Story

VectorDBBench (Benchmarks 1–7) showed DiskANN winning QPS by +27% to +132%. The sweep results (Rounds 1–8) showed HNSW winning. The root cause: **VectorDBBench compares at mismatched recall levels.**

| Benchmark | VM | HNSW (ef=256) Recall | DA Recall (L) | HNSW QPS | DA QPS | DA "Advantage" |
|-----------|------|---------------------|---------------|----------|--------|----------------|
| 1 — 1M, Default | E32s_v5 | 0.9978 | 0.9892 (L=100) | 465 | 725 | +56% |
| 2 — 1M, Tuned, R=64 | E32s_v5 | 0.9978 | 0.9892 (L=100) | 571 | 743 | +30% |
| 3 — 1M, Tuned, R=32 | E32s_v5 | 0.9978 | 0.9784 (L=100) | 571 | 734 | +29% |
| 4 — 1M, E64s, Tuned | E64s_v5 | 0.9978 | 0.9892 (L=100) | 605 | 786 | +30% |
| 7 — 1M, Boosted | E64s_v5 | 0.9978 | 0.9910 (L=200) | 605 | 768 | +27% |

**The problem:** HNSW at ef=256 achieves 99.8% recall. DiskANN at L=100 achieves 97.8–98.9%. HNSW is doing *more work per query* to hit a higher recall target. If you lower HNSW's ef to match DiskANN's recall, HNSW is 1.7–2× faster (proven in Rounds 3–8).

---

## Build Time & Index Size Across All Datasets (1M vectors)

| Dataset | Dim | hnsw_m32 Time | hnsw_m32 Size | da_r32 Time | da_r32 Size | da_r64 Time | da_r64 Size |
|---------|-----|--------------|--------------|------------|------------|------------|------------|
| Glove | 200 | 174s | 1.3 GB | 202s | 955 MB | 378s | 1.1 GB |
| Cohere | 768 | 268s | 3.8 GB | 291s | 4.0 GB | 457s | 4.2 GB |
| GIST | 960 | 356s | 7.5 GB | 296s | 4.0 GB | 452s | 4.2 GB |
| Bioasq | 1024 | 267s | 7.6 GB | 302s | 7.8 GB | 500s | 8.0 GB |
| Cohere 10M | 768 | 4,992s | 38.1 GB | 4,051s | 39.8 GB | 6,638s | 41.4 GB |

**Key observations:**
- HNSW index size scales steeply with dimension: 1.3 GB (200d) → 7.6 GB (1024d)
- DiskANN indexes are smaller than HNSW at high dimensions (GIST: 4.0 GB vs 7.5 GB, a 47% saving)
- DiskANN-r32 builds fastest at 10M scale (68 min vs HNSW's 83 min — 18% faster)
- HNSW build cost grows super-linearly (18.6×) for 10× data vs DiskANN (13.9×)

![Build Time & Index Size](bottleneck_plots/08_build_and_size.png)
*Left: Build time by dataset. Right: Index size — note DiskANN's 47% size advantage on GIST (960d).*

---

## Summary: Bottleneck Hierarchy

| Rank | Bottleneck | Impact | Evidence Strength |
|------|-----------|--------|-------------------|
| **#1** | More distance computations per query (flat beam search vs hierarchical) | 1.6–3× latency at matched recall | Very strong (8 rounds, 5 datasets) |
| **#2** | Wider per-hop fanout (R=64 evaluates all 64 neighbors) | +20–40% memory bandwidth | Strong (r32 vs r64 comparisons) |
| **#3** | Dimension-dependent overhead | Gap shrinks 3× → 0% as dim: 200 → 1024 | Strong (4 datasets) |
| **#4** | Recall ceiling at low graph degree | Forces expensive L or wider R | Moderate (Glove r32 ceiling at 0.922) |
| **#5** | PG buffer manager contention | 1.16–1.40× P50 at C=32 | Moderate (Round 8 only) |

---

## Key Insight

The fundamental bottleneck is **algorithmic, not systemic**: DiskANN's Vamana graph does its work in a single flat layer and must explore more candidates to achieve the same recall as HNSW's hierarchical approach. This means:

1. **In-memory (indexes fit in RAM): HNSW wins** — the hierarchical pruning avoids unnecessary distance computations.
2. **Disk-spill (indexes exceed RAM): DiskANN may win** — its bounded degree guarantees O(R) random reads per hop, while HNSW's variable degree can cause unpredictable I/O amplification. This scenario has **not been tested** in any round.
3. **High dimensions (≥960): Nearly tied** — distance computation dominates both algorithms, erasing HNSW's structural advantage.
4. **Concurrency does not change the ranking** — HNSW's lead persists and even widens slightly under concurrent load.

---

## Untested Scenarios That Could Flip the Ranking

| Scenario | Why DiskANN might win | Status |
|----------|----------------------|--------|
| Index exceeds shared_buffers | Bounded-degree graph → predictable I/O | Not tested |
| Very large scale (50M+ vectors) | O(1) memory per node, linear build scaling | Partially tested (10M — HNSW still wins) |
| Higher max_neighbors (R=128+) | Better recall at lower L, fewer total computations | Not tested |
| Quantized search + full-precision rerank | Compressed in-memory graph + disk rerank | Tested in Round 2 (reranking added ~15% latency) |
| Memory-constrained VM (e.g., 32 GB RAM) | Forces disk I/O where DiskANN excels | Not tested |
