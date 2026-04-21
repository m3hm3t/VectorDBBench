#!/usr/bin/env python3
"""Compare c-hot-path ON vs c-hot-path OFF vs main (no-prefetch) vs HNSW baseline."""
import json

def load(path):
    with open(path) as f:
        return json.load(f)

chp_on  = load('benchmark/results_c_hot_path_on/cohere_medium_1m/benchmark_results.json')
chp_off = load('benchmark/results_c_hot_path_no_prefetch/cohere_medium_1m/benchmark_results.json')
main_np = load('benchmark/results_main_no_prefetch/cohere_medium_1m/benchmark_results.json')
hnsw    = load('benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json')

# Also load main with prefetch ON (default) if available
try:
    main_pf = load('benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json')
    has_main_pf = True
except FileNotFoundError:
    has_main_pf = False

def get_idx(data, name):
    return data['indexes'][name]

def get_serial(idx):
    return {r['search_param_value']: r['median'] for r in idx['search_results']}

def get_concurrent(idx):
    out = {}
    for r in idx['concurrent_results']:
        sv = r['search_param_value']
        out[sv] = {}
        for c_str, metrics in r['concurrency'].items():
            out[sv][int(c_str)] = metrics
    return out

# ═══════════════════════════════════════════════════════════════════════════
# BUILD METRICS
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 85)
print("BUILD METRICS")
print("=" * 85)
fmt = "{:35s} {:>10s} {:>10s}"
print(fmt.format("Config", "Build(s)", "Size(GB)"))
print("-" * 60)

builds = [
    ("HNSW M=32", hnsw, "hnsw_m32"),
    ("Main R=32 (prefetch OFF)", main_np, "diskann_r32_no_prefetch"),
    ("c-hot-path R=32 (GUCs OFF)", chp_off, "diskann_r32_no_prefetch"),
    ("c-hot-path R=32 (GUCs ON)", chp_on, "diskann_r32_c_hot_path"),
]
if has_main_pf:
    builds.insert(1, ("Main R=32 (prefetch ON)", main_pf, "diskann_r32"))

for label, data, idx_name in builds:
    idx = get_idx(data, idx_name)
    bt = idx['build_time_s']
    sz = idx['index_size_bytes'] / 1e9
    print(fmt.format(label, f"{bt:.1f}", f"{sz:.2f}"))

print()
builds_r64 = [
    ("Main R=64 (prefetch OFF)", main_np, "diskann_r64_no_prefetch"),
    ("c-hot-path R=64 (GUCs OFF)", chp_off, "diskann_r64_no_prefetch"),
    ("c-hot-path R=64 (GUCs ON)", chp_on, "diskann_r64_c_hot_path"),
]
if has_main_pf:
    builds_r64.insert(0, ("Main R=64 (prefetch ON)", main_pf, "diskann_r64"))

for label, data, idx_name in builds_r64:
    idx = get_idx(data, idx_name)
    bt = idx['build_time_s']
    sz = idx['index_size_bytes'] / 1e9
    print(fmt.format(label, f"{bt:.1f}", f"{sz:.2f}"))

# ═══════════════════════════════════════════════════════════════════════════
# SERIAL R=32
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 95)
print("SERIAL SEARCH: R=32 Comparison")
print("=" * 95)

datasets = [
    ("c-hot-path R=32 ON",  get_serial(get_idx(chp_on, 'diskann_r32_c_hot_path'))),
    ("c-hot-path R=32 OFF", get_serial(get_idx(chp_off, 'diskann_r32_no_prefetch'))),
    ("main R=32 (pf OFF)",  get_serial(get_idx(main_np, 'diskann_r32_no_prefetch'))),
    ("HNSW M=32",           get_serial(get_idx(hnsw, 'hnsw_m32'))),
]
if has_main_pf:
    datasets.insert(3, ("main R=32 (pf ON)", get_serial(get_idx(main_pf, 'diskann_r32'))))

# Reference is main with prefetch OFF
ref = get_serial(get_idx(main_np, 'diskann_r32_no_prefetch'))

hdr = f"{'SV':>5s}  {'Config':25s} {'QPS':>7s} {'Recall':>8s} {'P50':>7s} {'P99':>7s}  {'vs main':>8s}"
print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 100, 150, 200, 300, 400]:
    for label, d in datasets:
        if sv in d:
            m = d[sv]
            ratio = ""
            if sv in ref and "main" not in label.lower() or "pf ON" in label:
                ratio = f"{m['qps']/ref[sv]['qps']:.2f}x"
            print(f"{sv:5d}  {label:25s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# ═══════════════════════════════════════════════════════════════════════════
# SERIAL R=64
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 95)
print("SERIAL SEARCH: R=64 Comparison")
print("=" * 95)

datasets_r64 = [
    ("c-hot-path R=64 ON",  get_serial(get_idx(chp_on, 'diskann_r64_c_hot_path'))),
    ("c-hot-path R=64 OFF", get_serial(get_idx(chp_off, 'diskann_r64_no_prefetch'))),
    ("main R=64 (pf OFF)",  get_serial(get_idx(main_np, 'diskann_r64_no_prefetch'))),
]
if has_main_pf:
    datasets_r64.insert(3, ("main R=64 (pf ON)", get_serial(get_idx(main_pf, 'diskann_r64'))))

ref64 = get_serial(get_idx(main_np, 'diskann_r64_no_prefetch'))

print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 100, 150, 200, 300, 400]:
    for label, d in datasets_r64:
        if sv in d:
            m = d[sv]
            ratio = ""
            if sv in ref64 and "main" not in label.lower() or "pf ON" in label:
                ratio = f"{m['qps']/ref64[sv]['qps']:.2f}x"
            print(f"{sv:5d}  {label:25s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# ═══════════════════════════════════════════════════════════════════════════
# CONCURRENT R=32 C=32
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 95)
print("CONCURRENT SEARCH (C=32): R=32 Comparison")
print("=" * 95)

C = 32
c_datasets = [
    ("c-hot-path R=32 ON",  get_concurrent(get_idx(chp_on, 'diskann_r32_c_hot_path'))),
    ("c-hot-path R=32 OFF", get_concurrent(get_idx(chp_off, 'diskann_r32_no_prefetch'))),
    ("main R=32 (pf OFF)",  get_concurrent(get_idx(main_np, 'diskann_r32_no_prefetch'))),
    ("HNSW M=32",           get_concurrent(get_idx(hnsw, 'hnsw_m32'))),
]
if has_main_pf:
    c_datasets.insert(3, ("main R=32 (pf ON)", get_concurrent(get_idx(main_pf, 'diskann_r32'))))

ref_c = get_concurrent(get_idx(main_np, 'diskann_r32_no_prefetch'))

print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 100, 150, 200, 300, 400]:
    for label, d in c_datasets:
        if sv in d and C in d[sv]:
            m = d[sv][C]
            ratio = ""
            if sv in ref_c and C in ref_c[sv] and ("main" not in label.lower() or "pf ON" in label):
                ratio = f"{m['qps']/ref_c[sv][C]['qps']:.2f}x"
            print(f"{sv:5d}  {label:25s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# ═══════════════════════════════════════════════════════════════════════════
# CONCURRENT R=64 C=32
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 95)
print("CONCURRENT SEARCH (C=32): R=64 Comparison")
print("=" * 95)

c_datasets_r64 = [
    ("c-hot-path R=64 ON",  get_concurrent(get_idx(chp_on, 'diskann_r64_c_hot_path'))),
    ("c-hot-path R=64 OFF", get_concurrent(get_idx(chp_off, 'diskann_r64_no_prefetch'))),
    ("main R=64 (pf OFF)",  get_concurrent(get_idx(main_np, 'diskann_r64_no_prefetch'))),
]
if has_main_pf:
    c_datasets_r64.insert(3, ("main R=64 (pf ON)", get_concurrent(get_idx(main_pf, 'diskann_r64'))))

ref_c64 = get_concurrent(get_idx(main_np, 'diskann_r64_no_prefetch'))

print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 100, 150, 200, 300, 400]:
    for label, d in c_datasets_r64:
        if sv in d and C in d[sv]:
            m = d[sv][C]
            ratio = ""
            if sv in ref_c64 and C in ref_c64[sv] and ("main" not in label.lower() or "pf ON" in label):
                ratio = f"{m['qps']/ref_c64[sv][C]['qps']:.2f}x"
            print(f"{sv:5d}  {label:25s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# ═══════════════════════════════════════════════════════════════════════════
# SPEEDUP SUMMARY
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 95)
print("SPEEDUP SUMMARY: c-hot-path GUCs ON / main (no-prefetch OFF)")
print("=" * 95)

on_r32  = get_serial(get_idx(chp_on, 'diskann_r32_c_hot_path'))
on_r64  = get_serial(get_idx(chp_on, 'diskann_r64_c_hot_path'))
off_r32 = get_serial(get_idx(chp_off, 'diskann_r32_no_prefetch'))
off_r64 = get_serial(get_idx(chp_off, 'diskann_r64_no_prefetch'))
m_r32   = get_serial(get_idx(main_np, 'diskann_r32_no_prefetch'))
m_r64   = get_serial(get_idx(main_np, 'diskann_r64_no_prefetch'))

on_r32_c  = get_concurrent(get_idx(chp_on, 'diskann_r32_c_hot_path'))
on_r64_c  = get_concurrent(get_idx(chp_on, 'diskann_r64_c_hot_path'))
m_r32_c   = get_concurrent(get_idx(main_np, 'diskann_r32_no_prefetch'))
m_r64_c   = get_concurrent(get_idx(main_np, 'diskann_r64_no_prefetch'))

fmt2 = "{:>5s}  {:>14s}  {:>14s}  {:>14s}  {:>14s}"
print(fmt2.format("SV", "R32 Serial", "R32 C=32", "R64 Serial", "R64 C=32"))
print("-" * 75)
for sv in [10, 20, 100, 150, 200, 300, 400]:
    vals = []
    for on_d, ref_d in [(on_r32, m_r32), (on_r32_c, m_r32_c), (on_r64, m_r64), (on_r64_c, m_r64_c)]:
        if sv in on_d and sv in ref_d:
            if isinstance(on_d[sv], dict) and 'qps' in on_d[sv]:
                vals.append(f"{on_d[sv]['qps']/ref_d[sv]['qps']:.2f}x")
            elif isinstance(on_d[sv], dict) and C in on_d[sv]:
                vals.append(f"{on_d[sv][C]['qps']/ref_d[sv][C]['qps']:.2f}x")
            else:
                vals.append("N/A")
        else:
            vals.append("N/A")
    print(fmt2.format(str(sv), *vals))

print()
print("=" * 95)
print("SPEEDUP SUMMARY: c-hot-path GUCs ON / c-hot-path GUCs OFF")
print("=" * 95)
print(fmt2.format("SV", "R32 Serial", "R32 C=32", "R64 Serial", "R64 C=32"))
print("-" * 75)

off_r32_c = get_concurrent(get_idx(chp_off, 'diskann_r32_no_prefetch'))
off_r64_c = get_concurrent(get_idx(chp_off, 'diskann_r64_no_prefetch'))

for sv in [10, 20, 100, 150, 200, 300, 400]:
    vals = []
    for on_d, ref_d in [(on_r32, off_r32), (on_r32_c, off_r32_c), (on_r64, off_r64), (on_r64_c, off_r64_c)]:
        if sv in on_d and sv in ref_d:
            if isinstance(on_d[sv], dict) and 'qps' in on_d[sv]:
                vals.append(f"{on_d[sv]['qps']/ref_d[sv]['qps']:.2f}x")
            elif isinstance(on_d[sv], dict) and C in on_d[sv]:
                vals.append(f"{on_d[sv][C]['qps']/ref_d[sv][C]['qps']:.2f}x")
            else:
                vals.append("N/A")
        else:
            vals.append("N/A")
    print(fmt2.format(str(sv), *vals))
