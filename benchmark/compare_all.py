import json, numpy as np

files = {
    'hnsw': 'benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json',
    'da_baseline': 'benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json',
    'opt2': 'benchmark/results_perf_opt_2/cohere_medium_1m/benchmark_results.json',
    'opt3': 'benchmark/results_perf_opt_3/cohere_medium_1m/benchmark_results.json',
}

data = {}
for name, path in files.items():
    with open(path) as f:
        data[name] = json.load(f)

hi = data['hnsw']['indexes']['hnsw_m32']
di32 = data['da_baseline']['indexes']['diskann_r32']
di64 = data['da_baseline']['indexes']['diskann_r64']
o2 = data['opt2']['indexes']['diskann_r32']
o3 = data['opt3']['indexes']['diskann_r32']

def extract_serial(idx):
    rows = []
    for sr in idx['search_results']:
        m = sr['median']
        rows.append((m['recall'], m['qps'], m['p99_ms'], sr['search_param_value']))
    return sorted(rows, key=lambda x: x[0])

def extract_conc(idx, c):
    rows = []
    for cr in idx['concurrent_results']:
        serial_match = None
        for sr in idx['search_results']:
            if sr['search_param_value'] == cr['search_param_value']:
                serial_match = sr['median']['recall']
                break
        cs = str(c)
        if cs in cr['concurrency']:
            cd = cr['concurrency'][cs]
            rows.append((serial_match, cd['qps'], cd['p99_ms'], cr['search_param_value']))
    return sorted(rows, key=lambda x: x[0])

def interp_val(data_list, target_recall, idx=1):
    recalls = [d[0] for d in data_list]
    vals = [d[idx] for d in data_list]
    if target_recall < min(recalls) or target_recall > max(recalls):
        return None
    return float(np.interp(target_recall, recalls, vals))

# Extract all
hs = extract_serial(hi)
ds32 = extract_serial(di32)
ds64 = extract_serial(di64)
os2 = extract_serial(o2)
os3 = extract_serial(o3)

checkpoints = [0.90, 0.93, 0.95, 0.97, 0.98, 0.985, 0.99, 0.993, 0.995]

def fq(v):
    return f"{v:>8.0f}" if v else f"{'N/A':>8}"

def fm(v):
    return f"{v:>6.2f}ms" if v else f"{'N/A':>8}"

def fr(a, b):
    return f"{a/b:.2f}x" if a and b else "N/A"

print("=== BUILD SUMMARY ===")
for label, idx in [('HNSW M32', hi), ('DA R32 baseline', di32), ('DA R64 baseline', di64), ('DA R32 opt2', o2), ('DA R32 opt3', o3)]:
    print(f"  {label:20s}: build={idx['build_time_s']:.1f}s, size={idx['index_size_mb']:.0f}MB")

print("\n=== SERIAL QPS AT MATCHED RECALL ===")
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'Opt3':>8} | {'H/DA32':>7} | {'H/Opt2':>7} | {'H/Opt3':>7} | {'Opt2/DA':>7} | {'Opt3/DA':>7}")
for rc in checkpoints:
    hq = interp_val(hs, rc); dq = interp_val(ds32, rc); d64q = interp_val(ds64, rc)
    oq2 = interp_val(os2, rc); oq3 = interp_val(os3, rc)
    print(f"{rc:>7.3f} | {fq(hq)} | {fq(dq)} | {fq(d64q)} | {fq(oq2)} | {fq(oq3)} | {fr(hq,dq):>7} | {fr(hq,oq2):>7} | {fr(hq,oq3):>7} | {fr(oq2,dq):>7} | {fr(oq3,dq):>7}")

print("\n=== SERIAL P99 AT MATCHED RECALL ===")
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'Opt3':>8}")
for rc in checkpoints:
    hp = interp_val(hs, rc, 2); dp = interp_val(ds32, rc, 2); d64p = interp_val(ds64, rc, 2)
    op2 = interp_val(os2, rc, 2); op3 = interp_val(os3, rc, 2)
    print(f"{rc:>7.3f} | {fm(hp)} | {fm(dp)} | {fm(d64p)} | {fm(op2)} | {fm(op3)}")

print("\n=== CONCURRENT QPS C=32 AT MATCHED RECALL ===")
hc = extract_conc(hi, 32); dc32 = extract_conc(di32, 32); dc64 = extract_conc(di64, 32)
oc2 = extract_conc(o2, 32); oc3 = extract_conc(o3, 32)
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'Opt3':>8} | {'H/DA32':>7} | {'H/Opt2':>7} | {'H/Opt3':>7}")
for rc in checkpoints:
    hq = interp_val(hc, rc); dq = interp_val(dc32, rc); d64q = interp_val(dc64, rc)
    oq2 = interp_val(oc2, rc); oq3 = interp_val(oc3, rc)
    print(f"{rc:>7.3f} | {fq(hq)} | {fq(dq)} | {fq(d64q)} | {fq(oq2)} | {fq(oq3)} | {fr(hq,dq):>7} | {fr(hq,oq2):>7} | {fr(hq,oq3):>7}")

print("\n=== CONCURRENT P99 C=32 AT MATCHED RECALL ===")
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'Opt3':>8}")
for rc in checkpoints:
    hp = interp_val(hc, rc, 2); dp = interp_val(dc32, rc, 2); d64p = interp_val(dc64, rc, 2)
    op2 = interp_val(oc2, rc, 2); op3 = interp_val(oc3, rc, 2)
    print(f"{rc:>7.3f} | {fm(hp)} | {fm(dp)} | {fm(d64p)} | {fm(op2)} | {fm(op3)}")

print("\n=== CONCURRENCY SCALING AT ~0.99 RECALL ===")
for c in [1, 4, 8, 16, 32]:
    hcc = extract_conc(hi, c); dcc = extract_conc(di32, c)
    occ2 = extract_conc(o2, c); occ3 = extract_conc(o3, c)
    hq = interp_val(hcc, 0.99); dq = interp_val(dcc, 0.99)
    oq2 = interp_val(occ2, 0.99); oq3 = interp_val(occ3, 0.99)
    print(f"  C={c:>2}: HNSW={fq(hq)} DA32={fq(dq)} Opt2={fq(oq2)} Opt3={fq(oq3)} H/DA32={fr(hq,dq)}")
