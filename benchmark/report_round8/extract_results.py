#!/usr/bin/env python3
"""Extract Round 8 results into readable tables."""
import json, sys

with open('/root/VectorDBBench/benchmark/report_round8/cohere_medium_1m/benchmark_results.json') as f:
    data = json.load(f)

c = data['config']
print(f"Dataset: {c['dataset']}, {c['num_vectors']:,} vecs, {c['dim']}-dim, {c['distance_metric']}")
print()

# Serial results
print("=" * 90)
print("SERIAL RESULTS")
print("=" * 90)
print(f"{'Index':<15} {'Param':>5} {'QPS':>8} {'R@10':>7} {'P50ms':>7} {'P99ms':>7}")
print("-" * 90)
for idx_name, idx in data['indexes'].items():
    for sr in idx['search_results']:
        m = sr['median']
        print(f"{idx_name:<15} {sr['search_param_value']:>5} {m['qps']:>8.1f} {m['recall']:>7.4f} {m['p50_ms']:>7.2f} {m['p99_ms']:>7.2f}")
    print()

# Build summary  
print("BUILD SUMMARY")
print("-" * 60)
for idx_name, idx in data['indexes'].items():
    print(f"  {idx_name:<15} build={idx['build_time_s']:.1f}s  size={idx['index_size_mb']:.0f}MB")
print()

# Concurrent results - condensed
print("=" * 110)
print("CONCURRENT RESULTS")
print("=" * 110)
for idx_name, idx in data['indexes'].items():
    print(f"\n  {idx_name}:")
    print(f"  {'Param':>5} {'C':>3} {'QPS':>9} {'R@10':>7} {'P50ms':>8} {'P99ms':>8} {'TotalQ':>8}")
    print(f"  {'-'*55}")
    for cr in idx.get('concurrent_results', []):
        sv = cr['search_param_value']
        for c_str in sorted(cr['concurrency'].keys(), key=int):
            m = cr['concurrency'][c_str]
            print(f"  {sv:>5} {m['concurrency']:>3} {m['qps']:>9.1f} {m['recall']:>7.4f} {m['p50_ms']:>8.2f} {m['p99_ms']:>8.2f} {m['total_queries']:>8}")

# Key comparison: recall-matched QPS at C=32
print()
print("=" * 90)
print("RECALL-MATCHED COMPARISON AT C=32 (highest concurrency)")
print("=" * 90)
# Build recall->qps for each index at C=32
for idx_name, idx in data['indexes'].items():
    serial_pts = [(sr['median']['recall'], sr['median']['qps']) for sr in idx['search_results']]
    conc32_pts = []
    for cr in idx.get('concurrent_results', []):
        m = cr['concurrency'].get('32')
        if m:
            conc32_pts.append((m['recall'], m['qps']))
    
    print(f"\n  {idx_name}:")
    print(f"    {'Recall':>7} {'Serial QPS':>11} {'C=32 QPS':>10} {'Speedup':>8}")
    print(f"    {'-'*40}")
    # Match by param value
    for i, sr in enumerate(idx['search_results']):
        s_r = sr['median']['recall']
        s_q = sr['median']['qps']
        cr_list = idx.get('concurrent_results', [])
        if i < len(cr_list):
            m32 = cr_list[i]['concurrency'].get('32')
            if m32:
                c_q = m32['qps']
                print(f"    {s_r:>7.4f} {s_q:>11.1f} {c_q:>10.1f} {c_q/s_q:>7.1f}x")

# Scaling analysis
print()
print("=" * 90)
print("CONCURRENCY SCALING (QPS at each C level, select param values)")
print("=" * 90)
target_recalls = {
    'hnsw_m32': [100, 200, 400],
    'diskann_r32': [100, 200, 400],
    'diskann_r64': [100, 200, 400],
}
for idx_name, idx in data['indexes'].items():
    params = target_recalls.get(idx_name, [])
    print(f"\n  {idx_name} (params={params}):")
    print(f"    {'Param':>5} {'C=1':>8} {'C=4':>8} {'C=8':>8} {'C=16':>8} {'C=32':>8} {'Scale':>6}")
    print(f"    {'-'*50}")
    for cr in idx.get('concurrent_results', []):
        if cr['search_param_value'] in params:
            sv = cr['search_param_value']
            qps_vals = {}
            for c_str in ['1', '4', '8', '16', '32']:
                m = cr['concurrency'].get(c_str)
                qps_vals[c_str] = m['qps'] if m else 0
            scale = qps_vals['32'] / qps_vals['1'] if qps_vals['1'] > 0 else 0
            print(f"    {sv:>5} {qps_vals['1']:>8.0f} {qps_vals['4']:>8.0f} {qps_vals['8']:>8.0f} {qps_vals['16']:>8.0f} {qps_vals['32']:>8.0f} {scale:>5.1f}x")
