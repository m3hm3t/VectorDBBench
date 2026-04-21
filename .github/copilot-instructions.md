# Copilot Instructions

## SSH / SCP to VMs
- Always use: `ssh -i ~/.ssh/id_rsa_nopass azureuser@<host>`
- Always use: `scp -i ~/.ssh/id_rsa_nopass <src> azureuser@<host>:<dst>`
- Add `-o StrictHostKeyChecking=no` when connecting to a new/recreated VM

## Azure VM details
- Resource group (eastus): `pg-diskann-rg`
- Resource group (australia east): `pg-diskann-rg-auseast`
- VM names follow pattern: `pg-diskann-vm-d32v6`, `pg-diskann-vm-d32v6-2`, `pg-diskann-vm-d32v6-3`, `pg-diskann-vm-d32v6-auseast`

## Running commands remotely via Azure CLI
```bash
az vm run-command invoke \
  --resource-group pg-diskann-rg \
  --name <vm-name> \
  --command-id RunShellScript \
  --scripts @/tmp/<script>.sh \
  --query "value[0].message" -o tsv
```

## PostgreSQL on VMs
- pgenv install path: `~/.pgenv/pgsql/bin` (symlink) or `~/.pgenv/pgsql-17.7/bin`
- Always set PATH on VM: `export PATH=~/.pgenv/pgsql/bin:$PATH`
- Default DB user: `postgres`, password: `bench123`, dbname: `vectordb`

## VectorDBBench on VMs
- Repo location: `~/VectorDBBench`
- Activate venv: `source ~/VectorDBBench/.venv/bin/activate`
- Results location on VM: `~/VectorDBBench/vectordb_bench/results/`
- Results location locally: `/root/VectorDBBench/vectordb_bench/results/`

## Copying results back locally
```bash
scp -i ~/.ssh/id_rsa_nopass azureuser@<host>:~/VectorDBBench/vectordb_bench/results/<type>/<file>.json \
    /root/VectorDBBench/vectordb_bench/results/<type>/
```

## Report style
- Never use em dashes (" — " or "—") in reports. Use commas, periods, semicolons, or parentheses instead.

## Python
- Always use `python3`, never `python`

## Word document generation
- Use `python-docx` + `matplotlib` to generate `.docx` files with embedded charts
- Create a standalone generator script (e.g., `generate_<name>_docx.py`) next to the markdown report
- Hardcode all data from the markdown into the script (no runtime JSON parsing)
- Always include a consistent color palette and chart style across reports
- Print file size and chart count on completion

## Benchmark plots
- Color scheme: HNSW = yellow/gold (`#d4a017`), DiskANN = green (`#2ca02c`)
- Always show only the best DiskANN output (Pareto frontier of R=32 and R=64 combined)
- Do not label DiskANN as "(best)" in legends; just use "DiskANN"
- Filter out data points with recall below 0.90; x-axis starts at 0.88
- Summary annotations at 90% recall for QPS and latency plots
- Each plot has a summary header line (italic, below suptitle) with key finding at 90% recall
- Generate a combined `all_plots.png` tiling all 5 plots (build, qps serial, qps concurrent, p99, p50) in a 3x2 grid
- No ratio plot (hnsw_advantage_ratio.png) by default
- High granularity: x-axis major ticks every 0.01 recall, minor every 0.005; minor y-axis ticks; dotted minor gridlines
- Latency plots use log scale on y-axis
- Ratio plots: HNSW/DiskANN (>1.0 = HNSW faster), 50 interpolation points
- Plot generator script lives next to the results dir (e.g., `generate_plots_v2.py`)
- Output PNGs go into a `plots/` subdirectory

## Benchmark data locations (Cohere-Medium-1M, 768-dim, cosine, 1M vectors)
- HNSW M=32 baseline: `benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json`
- DiskANN R=32/R=64 baseline (main branch): `benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json`
- DiskANN R=32 perf_opt_2 (prealloc_neigh + batch_loop_prefetch + cache index): `benchmark/results_perf_opt_2/cohere_medium_1m/benchmark_results.json`
- DiskANN R=32 perf_opt_3 (opt2 + co-located page layout): `benchmark/results_perf_opt_3/cohere_medium_1m/benchmark_results.json`
- Comparison report: `benchmark/hnsw_vs_diskann_comparison.md`
- All benchmarks run on VM 20.213.73.125 (Azure Standard_D32s_v6, 32 vCPU, 128 GB RAM)
- Benchmark tool: `benchmark/sweep_benchmark.py`
