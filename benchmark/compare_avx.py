#!/usr/bin/env python3
"""Compare AVX2 vs AVX-512 HNSW benchmark results."""
import json

# Load both results
with open('results_hnsw_avx2/benchmark_results.json') as f:
    
    
with open('results_hnsw_avx512/benchmark_results.json') as f:
    avx512 = json.load(f)

def get_serial(data):
    results = {}
    for r in data['indexes']['hnsw_m32']['search_results']:
        ef = r['search_param_value']
        runs = r['runs']
        qps_list = sorted([run['qps'] for run in runs])
        p99_list = sorted([run['p99_ms'] for run in runs])
        p50_list = sorted([run['p50_ms'] for run in runs])
        median_idx = len(runs) // 2
        results[ef] = {
            'qps': qps_list[median_idx],
            'p50': p50_list[median_idx],
            'p99': p99_list[median_idx],
            'recall': runs[0]['recall']
        }
    return results

def get_concurrent(data):
    results = {}
    for r in data['indexes']['hnsw_m32']['concurrent_results']:
        ef = r['search_param_value']
        results[ef] = {}
        for c_str, c_data in r['concurrency'].items():
            c = int(c_str)
            results[ef][c] = {
                'qps': c_data['qps'],
                'p50': c_data['p50_ms'],
                'p99': c_data['p99_ms'],
                'recall': c_data['recall']
            }
    return results

avx2_s = get_serial(avx2)
avx512_s = get_serial(avx512)

print('=' * 95)
print('  SERIAL SEARCH: HNSW (pgvector) AVX2 vs AVX-512')
print('  Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)')
print('  Index: hnsw_m32 (m=32, ef_construction=256)')
print('=' * 95)
hdr = f'{"ef":>6} | {"AVX2 QPS":>10} {"AVX512 QPS":>11} {"d QPS":>8} | {"AVX2 P99":>10} {"AVX512 P99":>11} {"d P99":>8} | {"R@10":>6}'
print(hdr)
print('-' * 95)

qps_pcts = []
p99_pcts = []
for ef in sorted(avx2_s.keys()):
    a2 = avx2_s[ef]
    a5 = avx512_s.get(ef, {})
    if not a5:
        continue
    qps_pct = (a5['qps'] - a2['qps']) / a2['qps'] * 100
    p99_pct = (a5['p99'] - a2['p99']) / a2['p99'] * 100
    qps_pcts.append(qps_pct)
    p99_pcts.append(p99_pct)
    print(f'{ef:>6} | {a2["qps"]:>10.1f} {a5["qps"]:>11.1f} {qps_pct:>+7.1f}% | {a2["p99"]:>9.2f}ms {a5["p99"]:>10.2f}ms {p99_pct:>+7.1f}% | {a5["recall"]:.4f}')

print('-' * 95)
print(f'  Avg QPS change: {sum(qps_pcts)/len(qps_pcts):+.1f}%    Avg P99 change: {sum(p99_pcts)/len(p99_pcts):+.1f}%')
print()

# Build time comparison
avx2_bt = avx2['indexes']['hnsw_m32']['build_time_s']
avx512_bt = avx512['indexes']['hnsw_m32']['build_time_s']
bt_pct = (avx512_bt - avx2_bt) / avx2_bt * 100
print(f'  Build time: AVX2={avx2_bt:.1f}s  AVX-512={avx512_bt:.1f}s  ({bt_pct:+.1f}%)')
print()

# Concurrent results
avx2_c = get_concurrent(avx2)
avx512_c = get_concurrent(avx512)

print('=' * 95)
print('  CONCURRENT SEARCH: HNSW (pgvector) AVX2 vs AVX-512')
print('=' * 95)

# Show key ef values with all concurrency levels
key_efs = [10, 40, 100, 200, 400]
conc_qps_pcts = []

for ef in key_efs:
    if ef not in avx2_c or ef not in avx512_c:
        continue
    print(f'\n  ef_search = {ef}')
    print(f'  {"C":>4} | {"AVX2 QPS":>10} {"AVX512 QPS":>11} {"d QPS":>8} | {"AVX2 P99":>10} {"AVX512 P99":>11} {"d P99":>8}')
    print(f'  ----+{"-"*32}+{"-"*32}')
    for c in sorted(avx2_c[ef].keys()):
        if c not in avx512_c[ef]:
            continue
        a2 = avx2_c[ef][c]
        a5 = avx512_c[ef][c]
        qps_pct = (a5['qps'] - a2['qps']) / a2['qps'] * 100
        p99_pct = (a5['p99'] - a2['p99']) / a2['p99'] * 100
        conc_qps_pcts.append(qps_pct)
        print(f'  {c:>4} | {a2["qps"]:>10,.0f} {a5["qps"]:>11,.0f} {qps_pct:>+7.1f}% | {a2["p99"]:>9.2f}ms {a5["p99"]:>10.2f}ms {p99_pct:>+7.1f}%')

print()
print('-' * 95)
print(f'  Avg concurrent QPS change: {sum(conc_qps_pcts)/len(conc_qps_pcts):+.1f}%')

# C=32 summary across all ef values
print()
print('  C=32 Summary (max throughput):')
print(f'  {"ef":>6} | {"AVX2 QPS":>10} {"AVX512 QPS":>11} {"d QPS":>8}')
print(f'  ------+{"-"*32}')
c32_pcts = []
for ef in sorted(avx2_c.keys()):
    if ef not in avx512_c:
        continue
    if 32 not in avx2_c[ef] or 32 not in avx512_c[ef]:
        continue
    a2 = avx2_c[ef][32]
    a5 = avx512_c[ef][32]
    qps_pct = (a5['qps'] - a2['qps']) / a2['qps'] * 100
    c32_pcts.append(qps_pct)
    print(f'  {ef:>6} | {a2["qps"]:>10,.0f} {a5["qps"]:>11,.0f} {qps_pct:>+7.1f}%')
print(f'  ------+{"-"*32}')
print(f'  Avg C=32 QPS change: {sum(c32_pcts)/len(c32_pcts):+.1f}%')
