#!/usr/bin/env python3
"""Check S4.2 concurrent R=64 vs R=32 advantage at 0.98-0.99."""
import json

with open('cohere_medium_1m/benchmark_results.json') as f:
    nopf = json.load(f)

nopf_r32 = nopf['indexes']['diskann_r32_no_prefetch']
nopf_r64 = nopf['indexes']['diskann_r64_no_prefetch']

def get_c(idx, sv):
    for r in idx['concurrent_results']:
        if r['search_param_value'] == sv: return r['concurrency']['32']
    return None

# S4.2 0.98-0.99 recall range
# ~0.98: R=32 sv=100 vs R=64 sv=30
r32 = get_c(nopf_r32, 100)
r64 = get_c(nopf_r64, 30)
adv = (r64['qps'] - r32['qps']) / r32['qps'] * 100
print(f"~0.98: R=64 sv=30 ({r64['qps']:.0f}) vs R=32 sv=100 ({r32['qps']:.0f}): R=64 is {adv:+.1f}% faster")

# ~0.99: R=32 sv=150 vs R=64 sv=50
r32 = get_c(nopf_r32, 150)
r64 = get_c(nopf_r64, 50)
adv2 = (r64['qps'] - r32['qps']) / r32['qps'] * 100
print(f"~0.99: R=64 sv=50 ({r64['qps']:.0f}) vs R=32 sv=150 ({r32['qps']:.0f}): R=64 is {adv2:+.1f}% faster")

print(f"Range: {min(adv, adv2):.0f}% to {max(adv, adv2):.0f}%")
print(f"Report claims: 23-29%")

# Also verify S4.1 narrative: "~1.57x faster than DiskANN R=32"
# and "~2.12x faster than R=64"
print()
with open('../results_hnsw_baseline/cohere_medium_1m/benchmark_results.json') as f:
    hnsw_d = json.load(f)
hnsw = hnsw_d['indexes']['hnsw_m32']

def get_hc(sv):
    for r in hnsw['concurrent_results']:
        if r['search_param_value'] == sv: return r['concurrency']['32']
    return None

h200 = get_hc(200)
r32_300 = get_c(nopf_r32, 300)
r64_200 = get_c(nopf_r64, 200)
print(f"S4.1 ~0.997: HNSW={h200['qps']:.0f}, R=32={r32_300['qps']:.0f}, R=64={r64_200['qps']:.0f}")
print(f"  HNSW/R=32 = {h200['qps']/r32_300['qps']:.2f}x  (report: 1.57x)")
print(f"  HNSW/R=64 = {h200['qps']/r64_200['qps']:.2f}x  (report: 2.12x)")

# S4.3 concurrent speedup range: "6-9%" at low SV and "15-22%" at higher
print()
print("S4.3 speedup range check:")
with open('../results_main_baseline_v2/cohere_medium_1m/benchmark_results.json') as f:
    main_v2 = json.load(f)
pfon_r32 = main_v2['indexes']['diskann_r32']

def get_pfon_c(sv):
    for r in pfon_r32['concurrent_results']:
        if r['search_param_value'] == sv: return r['concurrency']['32']
    return None

for sv in [10, 20, 50, 100, 200, 400]:
    nopf_q = get_c(nopf_r32, sv)['qps']
    pfon_q = get_pfon_c(sv)['qps']
    sp = (nopf_q - pfon_q) / pfon_q * 100
    print(f"  sv={sv}: {sp:+.1f}%")
