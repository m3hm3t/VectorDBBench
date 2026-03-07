#!/bin/bash
set -e
source ~/bench_env/bin/activate
cd ~/benchmark
rm -f benchmark_run.log results/benchmark_results.json
echo "Starting benchmark at $(date)"
python3 -u sweep_benchmark.py --output-dir results 2>&1 | tee benchmark_run.log
echo "Finished at $(date)"
