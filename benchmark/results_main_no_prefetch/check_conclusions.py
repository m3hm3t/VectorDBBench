#!/usr/bin/env python3
"""Check conclusion claims against data."""
import json

with open('cohere_medium_1m/benchmark_results.json') as f:
    nopf = json.load(f)

nopf_r32 = nopf['indexes']['diskann_r32_no_prefetch']
nopf_r64 = nopf['indexes']['diskann_r64_no_prefetch']

def get_s(idx, sv):
    for r in idx['search_results']:
        if r['search_param_value'] == sv: return r['median']
    return None

# Conclusion 4: "R=64 is 25-33% faster than R=32 at 0.98-0.99 recall"
r32_sv100 = get_s(nopf_r32, 100)
r64_sv30 = get_s(nopf_r64, 30)
adv_098 = (r64_sv30['qps'] - r32_sv100['qps']) / r32_sv100['qps'] * 100
print(f"~0.98: R=64 sv=30 ({r64_sv30['qps']:.1f}) vs R=32 sv=100 ({r32_sv100['qps']:.1f}): R=64 is {adv_098:+.1f}% faster")

r32_sv150 = get_s(nopf_r32, 150)
r64_sv50 = get_s(nopf_r64, 50)
adv_099 = (r64_sv50['qps'] - r32_sv150['qps']) / r32_sv150['qps'] * 100
print(f"~0.99: R=64 sv=50 ({r64_sv50['qps']:.1f}) vs R=32 sv=150 ({r32_sv150['qps']:.1f}): R=64 is {adv_099:+.1f}% faster")

print(f"Range: {min(adv_098, adv_099):.0f}% to {max(adv_098, adv_099):.0f}%")
print(f"Report claims: 25-33%")

# Conclusion 5: "R=64 is 34-50% slower than R=32 at R >= 0.999"
print()
print("Conclusion 5 check: R=64 vs R=32 at high recall")
r64_sv150 = get_s(nopf_r64, 150)
r64_sv300 = get_s(nopf_r64, 300)
r64_sv400 = get_s(nopf_r64, 400)
print(f"  R=64 sv=150: QPS={r64_sv150['qps']:.1f}, recall={r64_sv150['recall']:.4f}")
print(f"  R=64 sv=300: QPS={r64_sv300['qps']:.1f}, recall={r64_sv300['recall']:.4f}")
print(f"  R=64 sv=400: QPS={r64_sv400['qps']:.1f}, recall={r64_sv400['recall']:.4f}")

r32_sv300 = get_s(nopf_r32, 300)
r32_sv400 = get_s(nopf_r32, 400)
print(f"  R=32 sv=300: QPS={r32_sv300['qps']:.1f}, recall={r32_sv300['recall']:.4f}")
print(f"  R=32 sv=400: QPS={r32_sv400['qps']:.1f}, recall={r32_sv400['recall']:.4f}")

# At ~0.995: R=32 sv=300 R=0.9952 vs R=64 sv=150 R=0.997: R=32/R=64 = 118/124 = 0.95x
# At ~0.996+: R=32 sv=400 R=0.9961 vs R=64 sv=300 R=0.9986: R=32/R=64 = 83/55 = 1.51x (recall mismatch)
# The "34-50% slower" claim: R=64 sv=300 QPS=55 vs R=32 sv=400 QPS=83 -> (55-83)/83 = -33.7%
# and R=64 sv=400 QPS=36 vs R=32 sv=400 QPS=83 -> (36-83)/83 = -56.6%
slowdown_300 = (r64_sv300['qps'] - r32_sv400['qps']) / r32_sv400['qps'] * 100
slowdown_400 = (r64_sv400['qps'] - r32_sv400['qps']) / r32_sv400['qps'] * 100
print(f"  R=64 sv=300 vs R=32 sv=400: {slowdown_300:+.1f}%")
print(f"  R=64 sv=400 vs R=32 sv=400: {slowdown_400:+.1f}%")
print(f"  Report claims: '34-50% slower'")

# S2.1 text claim: "R=64 is 25-27% faster than R=32 at the 0.98-0.99 recall range"
print()
print("S2.1 narrative: 'R=64 is 25-27% faster than R=32 at 0.98-0.99'")
print(f"  Actual: {adv_098:.0f}% and {adv_099:.0f}%")
print(f"  Range: {min(adv_098, adv_099):.0f}-{max(adv_098, adv_099):.0f}%")

# S4.1 concurrent ratio range check
print()
print("S4.1 concurrent ratio range check")
def get_c(idx, sv):
    for r in idx['concurrent_results']:
        if r['search_param_value'] == sv: return r['concurrency']['32']
    return None

with open('../results_hnsw_baseline/cohere_medium_1m/benchmark_results.json') as f:
    hnsw_d = json.load(f)
hnsw = hnsw_d['indexes']['hnsw_m32']

# S4.1 ratios from the table
s41_data = [
    ("~0.89", 10, 10, None),
    ("~0.94", 20, 20, 10),
    ("~0.978", 40, 75, 30),
    ("~0.987", 64, 100, 50),
    ("~0.992", 100, 150, 75),
    ("~0.994", 128, 200, 100),
    ("~0.997", 200, 300, 200),
]
for target, h_ef, r32_sv, r64_sv in s41_data:
    h = get_c(hnsw, h_ef)
    r32 = get_c(nopf_r32, r32_sv)
    if h and r32:
        ratio = h['qps'] / r32['qps']
        print(f"  {target}: HNSW/R=32 = {h['qps']:.0f}/{r32['qps']:.0f} = {ratio:.2f}x")
    if r64_sv:
        r64 = get_c(nopf_r64, r64_sv)
        if h and r64:
            ratio64 = h['qps'] / r64['qps']
            print(f"         HNSW/R=64 = {h['qps']:.0f}/{r64['qps']:.0f} = {ratio64:.2f}x")
