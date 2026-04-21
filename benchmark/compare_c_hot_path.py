#!/usr/bin/env python3
"""Compare c-hot-path no-prefetch vs main no-prefetch vs HNSW baseline."""
import json

def load(path):
    with open(path) as f:
        return json.load(f)

chp = load('benchmark/results_c_hot_path_no_prefetch/cohere_medium_1m/benchmark_results.json')
main = load('benchmark/results_main_no_prefetch/cohere_medium_1m/benchmark_results.json')
hnsw = load('benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json')

def get_idx(data, name):
    return data['indexes'][name]

def get_serial(idx):
    """Return {sv: median_dict}"""
    return {r['search_param_value']: r['median'] for r in idx['search_results']}

def get_concurrent(idx):
    """Return {sv: {C: metrics}}"""
    out = {}
    for r in idx['concurrent_results']:
        sv = r['search_param_value']
        out[sv] = {}
        for c_str, metrics in r['concurrency'].items():
            out[sv][int(c_str)] = metrics
    return out

# Build info
print("=" * 80)
print("BUILD METRICS")
print("=" * 80)
fmt = "{:30s} {:>10s} {:>10s}"
print(fmt.format("Config", "Build(s)", "Size(GB)"))
print("-" * 55)

for label, data, idx_name in [
    ("HNSW M=32", hnsw, "hnsw_m32"),
    ("Main R=32 (no prefetch)", main, "diskann_r32_no_prefetch"),
    ("Main R=64 (no prefetch)", main, "diskann_r64_no_prefetch"),
    ("c-hot-path R=32 (no pf)", chp, "diskann_r32_no_prefetch"),
    ("c-hot-path R=64 (no pf)", chp, "diskann_r64_no_prefetch"),
]:
    idx = get_idx(data, idx_name)
    bt = idx['build_time_s']
    sz = idx['index_size_bytes'] / 1e9
    print(fmt.format(label, f"{bt:.1f}", f"{sz:.2f}"))

# Serial comparison R=32
print("\n" + "=" * 80)
print("SERIAL SEARCH: R=32 c-hot-path vs Main vs HNSW")
print("=" * 80)

chp_r32 = get_serial(get_idx(chp, 'diskann_r32_no_prefetch'))
main_r32 = get_serial(get_idx(main, 'diskann_r32_no_prefetch'))
hnsw_m32 = get_serial(get_idx(hnsw, 'hnsw_m32'))

hdr = f"{'SV':>5s}  {'Config':28s} {'QPS':>7s} {'Recall':>8s} {'P50':>7s} {'P99':>7s}  {'vs Main':>8s}"
print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 40, 100, 150, 200, 300, 400]:
    entries = []
    for label, d in [("c-hot-path R=32", chp_r32), ("main R=32", main_r32), ("HNSW M=32", hnsw_m32)]:
        if sv in d:
            entries.append((label, d[sv]))
    for label, m in entries:
        ratio = ""
        if "main" not in label and "HNSW" not in label and sv in main_r32:
            ratio = f"{m['qps']/main_r32[sv]['qps']:.2f}x"
        elif "HNSW" in label and sv in main_r32:
            ratio = f"{m['qps']/main_r32[sv]['qps']:.2f}x"
        print(f"{sv:5d}  {label:28s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# Serial comparison R=64
print("=" * 80)
print("SERIAL SEARCH: R=64 c-hot-path vs Main")
print("=" * 80)

chp_r64 = get_serial(get_idx(chp, 'diskann_r64_no_prefetch'))
main_r64 = get_serial(get_idx(main, 'diskann_r64_no_prefetch'))

hdr = f"{'SV':>5s}  {'Config':28s} {'QPS':>7s} {'Recall':>8s} {'P50':>7s} {'P99':>7s}  {'vs Main':>8s}"
print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 40, 100, 150, 200, 300, 400]:
    for label, d, ref in [("c-hot-path R=64", chp_r64, main_r64), ("main R=64", main_r64, None)]:
        if sv in d:
            m = d[sv]
            ratio = ""
            if ref and sv in ref:
                ratio = f"{m['qps']/ref[sv]['qps']:.2f}x"
            print(f"{sv:5d}  {label:28s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# Concurrent comparison R=32, C=32
print("=" * 80)
print("CONCURRENT SEARCH (C=32): R=32 c-hot-path vs Main vs HNSW")
print("=" * 80)

chp_r32_c = get_concurrent(get_idx(chp, 'diskann_r32_no_prefetch'))
main_r32_c = get_concurrent(get_idx(main, 'diskann_r32_no_prefetch'))
hnsw_m32_c = get_concurrent(get_idx(hnsw, 'hnsw_m32'))

hdr = f"{'SV':>5s}  {'Config':28s} {'QPS':>7s} {'Recall':>8s} {'P50':>7s} {'P99':>7s}  {'vs Main':>8s}"
print(hdr)
print("-" * len(hdr))

C = 32
for sv in [10, 20, 40, 100, 150, 200, 300, 400]:
    for label, d, ref in [
        ("c-hot-path R=32", chp_r32_c, main_r32_c),
        ("main R=32", main_r32_c, None),
        ("HNSW M=32", hnsw_m32_c, main_r32_c),
    ]:
        if sv in d and C in d[sv]:
            m = d[sv][C]
            ratio = ""
            if ref and sv in ref and C in ref[sv]:
                ratio = f"{m['qps']/ref[sv][C]['qps']:.2f}x"
            print(f"{sv:5d}  {label:28s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# Concurrent comparison R=64, C=32
print("=" * 80)
print("CONCURRENT SEARCH (C=32): R=64 c-hot-path vs Main")
print("=" * 80)

chp_r64_c = get_concurrent(get_idx(chp, 'diskann_r64_no_prefetch'))
main_r64_c = get_concurrent(get_idx(main, 'diskann_r64_no_prefetch'))

print(hdr)
print("-" * len(hdr))

for sv in [10, 20, 40, 100, 150, 200, 300, 400]:
    for label, d, ref in [
        ("c-hot-path R=64", chp_r64_c, main_r64_c),
        ("main R=64", main_r64_c, None),
    ]:
        if sv in d and C in d[sv]:
            m = d[sv][C]
            ratio = ""
            if ref and sv in ref and C in ref[sv]:
                ratio = f"{m['qps']/ref[sv][C]['qps']:.2f}x"
            print(f"{sv:5d}  {label:28s} {m['qps']:7.0f} {m['recall']:8.4f} {m['p50_ms']:7.2f} {m['p99_ms']:7.2f}  {ratio:>8s}")
    print()

# Summary: speedup table
print("=" * 80)
print("SPEEDUP SUMMARY: c-hot-path / main (no-prefetch)")
print("=" * 80)
fmt = "{:>5s}  {:>12s}  {:>12s}  {:>12s}  {:>12s}"
print(fmt.format("SV", "R32 Serial", "R32 C=32", "R64 Serial", "R64 C=32"))
print("-" * 65)
for sv in [10, 20, 40, 100, 150, 200, 300, 400]:
    vals = []
    for chp_d, main_d in [(chp_r32, main_r32), (chp_r32_c, main_r32_c), (chp_r64, main_r64), (chp_r64_c, main_r64_c)]:
        if sv in chp_d and sv in main_d:
            if isinstance(chp_d[sv], dict) and 'qps' in chp_d[sv]:
                vals.append(f"{chp_d[sv]['qps']/main_d[sv]['qps']:.2f}x")
            elif isinstance(chp_d[sv], dict) and C in chp_d[sv]:
                vals.append(f"{chp_d[sv][C]['qps']/main_d[sv][C]['qps']:.2f}x")
            else:
                vals.append("N/A")
        else:
            vals.append("N/A")
    print(fmt.format(str(sv), *vals))
