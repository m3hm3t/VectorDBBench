#!/usr/bin/env python3
"""Generate summary table with more optimistic DiskANN pairing + lower recall rows."""
import json

files = {
    'hnsw': 'benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json',
    'da': 'benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json',
    'opt2': 'benchmark/results_perf_opt_2/cohere_medium_1m/benchmark_results.json',
    'opt3': 'benchmark/results_perf_opt_3/cohere_medium_1m/benchmark_results.json',
}
data = {}
for k, p in files.items():
    with open(p) as f:
        data[k] = json.load(f)

hi = data['hnsw']['indexes']['hnsw_m32']
di = data['da']['indexes']['diskann_r32']
o2 = data['opt2']['indexes']['diskann_r32']
o3 = data['opt3']['indexes']['diskann_r32']

def build_lookup(idx):
    s = {}
    for sr in idx['search_results']:
        s[sr['search_param_value']] = sr['median']
    c = {}
    for cr in idx['concurrent_results']:
        c[cr['search_param_value']] = cr['concurrency']
    return s, c

hs, hc = build_lookup(hi)
ds, dc = build_lookup(di)
o2s, o2c = build_lookup(o2)
o3s, o3c = build_lookup(o3)

# Show all recall points side by side for reference
print("=== RECALL REFERENCE ===")
print(f"{'ef':>5} {'HNSW R':>8} {'HNSW QPS':>9} | {'sv':>5} {'DA R':>8} {'DA QPS':>8} {'opt2 QPS':>9} {'opt3 QPS':>9}")
hparams = sorted(hs.keys())
dparams = sorted(ds.keys())
for i in range(max(len(hparams), len(dparams))):
    hl = ""
    dl = ""
    if i < len(hparams):
        p = hparams[i]
        hl = f"{p:>5} {hs[p]['recall']:>8.4f} {hs[p]['qps']:>9.1f}"
    else:
        hl = " " * 25
    if i < len(dparams):
        p = dparams[i]
        dl = f"{p:>5} {ds[p]['recall']:>8.4f} {ds[p]['qps']:>8.1f} {o2s[p]['qps']:>9.1f} {o3s[p]['qps']:>9.1f}"
    print(f"{hl} | {dl}")

# More optimistic pairs: use lower sv (= higher DA QPS, slightly lower recall)
# Add lower recall rows
targets = [
    # (ef, sv, label)
    (10,  10,  "~0.89"),   # ef=10 R=0.897 vs sv=10 R=0.890
    (20,  30,  "~0.94"),   # ef=20 R=0.944 vs sv=30 R=0.946 (very close)
    (40,  50,  "~0.97"),   # ef=40 R=0.978 vs sv=50 R=0.966 (optimistic for DA)
    (64,  75,  "~0.98"),   # ef=64 R=0.987 vs sv=75 R=0.977 (optimistic)
    (100, 150, "~0.99"),   # ef=100 R=0.992 vs sv=150 R=0.989 (optimistic vs sv=200)
    (128, 200, "~0.993"),  # ef=128 R=0.994 vs sv=200 R=0.992 (optimistic vs sv=300)
    (200, 300, "~0.996"),  # ef=200 R=0.997 vs sv=300 R=0.994 (optimistic vs sv=400)
]

def pct(new, old):
    return (new - old) / old * 100

print("\n\n### Serial (Single Connection)\n")
print("| Recall | HNSW | QPS | DiskANN R32 | QPS | HNSW adv | With opt2 | With opt3 | Residual gap (opt3) |")
print("|-------:|------|----:|-------------|----:|---------:|----------:|----------:|--------------------:|")
for ef, sv, label in targets:
    h = hs[ef]; d = ds[sv]; o2d = o2s[sv]; o3d = o3s[sv]
    avg_r = (h['recall'] + d['recall']) / 2
    adv = h['qps'] / d['qps']
    o2p = pct(o2d['qps'], d['qps'])
    o3p = pct(o3d['qps'], d['qps'])
    res = h['qps'] / o3d['qps']
    print(f"| {avg_r:.3f} | ef={ef} | {h['qps']:.0f} | sv={sv} | {d['qps']:.0f} | {adv:.2f}x | {o2d['qps']:.0f} (+{o2p:.1f}%) | {o3d['qps']:.0f} (+{o3p:.1f}%) | {res:.2f}x |")
    # Also show recall gap
    print(f"    [HNSW R={h['recall']:.4f}, DA R={d['recall']:.4f}, gap={h['recall']-d['recall']:.4f}]")

print(f"\n### Concurrent (C=32)\n")
print("| Recall | HNSW | QPS | DiskANN R32 | QPS | HNSW adv | With opt2 | With opt3 | Residual gap (opt3) |")
print("|-------:|------|----:|-------------|----:|---------:|----------:|----------:|--------------------:|")
for ef, sv, label in targets:
    h32 = hc[ef]['32']; d32 = dc[sv]['32']; o2_32 = o2c[sv]['32']; o3_32 = o3c[sv]['32']
    h_r = hs[ef]['recall']; d_r = ds[sv]['recall']
    avg_r = (h_r + d_r) / 2
    adv = h32['qps'] / d32['qps']
    o2p = pct(o2_32['qps'], d32['qps'])
    o3p = pct(o3_32['qps'], d32['qps'])
    res = h32['qps'] / o3_32['qps']
    print(f"| {avg_r:.3f} | ef={ef} | {h32['qps']:,.0f} | sv={sv} | {d32['qps']:,.0f} | {adv:.2f}x | {o2_32['qps']:,.0f} (+{o2p:.1f}%) | {o3_32['qps']:,.0f} (+{o3p:.1f}%) | {res:.2f}x |")
    print(f"    [HNSW R={h_r:.4f}, DA R={d_r:.4f}, gap={h_r-d_r:.4f}]")
