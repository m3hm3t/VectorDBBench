#!/usr/bin/env python3
import json

with open('/root/VectorDBBench/benchmark/report_round4/benchmark_results.json') as f:
    data = json.load(f)

print("=" * 80)
print("ROUND 4 RESULTS SUMMARY")
print("=" * 80)

for idx in data['indexes']:
    name = idx['name']
    build = idx.get('build_time_s', 0)
    size_gb = idx.get('index_size_bytes', 0) / (1024**3)
    print(f"\n--- {name} (build={build:.1f}s, size={size_gb:.1f}GB) ---")

    print("  SERIAL:")
    for r in idx['serial_results']:
        print(f"    param={r['param_value']:>4}  QPS={r['qps']:>5}  recall={r['recall']:.4f}  P50={r['p50_ms']:.1f}ms  P99={r['p99_ms']:.1f}ms")

    print("  CONCURRENT:")
    for cr in idx['concurrent_results']:
        print(f"    param={cr['param_value']:>4}  C={cr['concurrency']:>3}  QPS={cr['qps']:>6}  recall={cr['recall']:.4f}  P50={cr['p50_ms']:.1f}ms  P99={cr['p99_ms']:.1f}ms  total={cr['total_queries']:>7}")

# Scaling analysis
print("\n" + "=" * 80)
print("CONCURRENCY SCALING ANALYSIS (at ~0.99 recall)")
print("=" * 80)

for idx in data['indexes']:
    name = idx['name']
    # Find concurrent results at ~0.99 recall
    target_params = {}
    for cr in idx['concurrent_results']:
        if cr['recall'] >= 0.988 and cr['recall'] <= 0.996:
            key = cr['param_value']
            if key not in target_params:
                target_params[key] = {}
            target_params[key][cr['concurrency']] = cr['qps']

    if target_params:
        # Pick the param closest to 0.99 recall
        best_param = list(target_params.keys())[0]
        levels = target_params[best_param]
        c1 = levels.get(1, 0)
        c10 = levels.get(10, 0)
        c50 = levels.get(50, 0)
        c100 = levels.get(100, 0)
        print(f"  {name} (param={best_param}):")
        print(f"    C=1: {c1:>6} QPS")
        print(f"    C=10: {c10:>6} QPS  ({c10/max(c1,1):.1f}x)")
        print(f"    C=50: {c50:>6} QPS  ({c50/max(c1,1):.1f}x)")
        print(f"    C=100: {c100:>6} QPS  ({c100/max(c1,1):.1f}x)")

# HNSW vs DiskANN comparison at C=100
print("\n" + "=" * 80)
print("HNSW vs DiskANN at HIGH CONCURRENCY (C=100)")
print("=" * 80)

for idx in data['indexes']:
    name = idx['name']
    print(f"  {name}:")
    for cr in idx['concurrent_results']:
        if cr['concurrency'] == 100:
            print(f"    param={cr['param_value']:>4}  QPS={cr['qps']:>6}  recall={cr['recall']:.4f}  P50={cr['p50_ms']:.1f}ms  P99={cr['p99_ms']:.1f}ms")
