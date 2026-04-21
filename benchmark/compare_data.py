import json, numpy as np

with open('benchmark/results_hnsw_vm1/cohere_medium_1m/benchmark_results.json') as f:
    hnsw = json.load(f)
with open('benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json') as f:
    da = json.load(f)
with open('benchmark/results_perf_opt_2/cohere_medium_1m/benchmark_results.json') as f:
    opt2 = json.load(f)

hi = hnsw['indexes']['hnsw_m32']
di32 = da['indexes']['diskann_r32']
di64 = da['indexes']['diskann_r64']
oi = opt2['indexes']['diskann_r32']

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

def interp_val(data, target_recall, idx=1):
    recalls = [d[0] for d in data]
    vals = [d[idx] for d in data]
    if target_recall < min(recalls) or target_recall > max(recalls):
        return None
    return float(np.interp(target_recall, recalls, vals))

hs = extract_serial(hi)
ds = extract_serial(di32)
d64s = extract_serial(di64)
os_ = extract_serial(oi)

checkpoints = [0.90, 0.93, 0.95, 0.97, 0.98, 0.985, 0.99, 0.993, 0.995]

def fmt_qps(v):
    return f"{v:>8.1f}" if v else f"{'N/A':>8}"

def fmt_ms(v):
    return f"{v:>6.2f}ms" if v else f"{'N/A':>8}"

def fmt_ratio(a, b):
    return f"{a/b:.2f}x" if a and b else "N/A"

print("=== SERIAL QPS AT MATCHED RECALL ===")
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'H/DA32':>7} | {'H/Opt2':>7}")
for rc in checkpoints:
    hq = interp_val(hs, rc, 1)
    dq = interp_val(ds, rc, 1)
    d64q = interp_val(d64s, rc, 1)
    oq = interp_val(os_, rc, 1)
    print(f"{rc:>7.3f} | {fmt_qps(hq)} | {fmt_qps(dq)} | {fmt_qps(d64q)} | {fmt_qps(oq)} | {fmt_ratio(hq, dq):>7} | {fmt_ratio(hq, oq):>7}")

print()
print("=== SERIAL P99 AT MATCHED RECALL ===")
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'H/DA32':>7}")
for rc in checkpoints:
    hp = interp_val(hs, rc, 2)
    dp = interp_val(ds, rc, 2)
    d64p = interp_val(d64s, rc, 2)
    op = interp_val(os_, rc, 2)
    print(f"{rc:>7.3f} | {fmt_ms(hp)} | {fmt_ms(dp)} | {fmt_ms(d64p)} | {fmt_ms(op)} | {fmt_ratio(hp, dp):>7}")

print()
print("=== CONCURRENT QPS C=32 AT MATCHED RECALL ===")
hc = extract_conc(hi, 32)
dc = extract_conc(di32, 32)
d64c = extract_conc(di64, 32)
oc = extract_conc(oi, 32)
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8} | {'H/DA32':>7} | {'H/Opt2':>7}")
for rc in checkpoints:
    hq = interp_val(hc, rc, 1)
    dq = interp_val(dc, rc, 1)
    d64q = interp_val(d64c, rc, 1)
    oq = interp_val(oc, rc, 1)
    print(f"{rc:>7.3f} | {fmt_qps(hq)} | {fmt_qps(dq)} | {fmt_qps(d64q)} | {fmt_qps(oq)} | {fmt_ratio(hq, dq):>7} | {fmt_ratio(hq, oq):>7}")

print()
print("=== CONCURRENCY SCALING AT ~0.99 RECALL ===")
for c in [1, 4, 8, 16, 32]:
    hcc = extract_conc(hi, c)
    dcc = extract_conc(di32, c)
    occ = extract_conc(oi, c)
    hq = interp_val(hcc, 0.99, 1)
    dq = interp_val(dcc, 0.99, 1)
    oq = interp_val(occ, 0.99, 1)
    print(f"  C={c:>2}: HNSW={fmt_qps(hq)} DA32={fmt_qps(dq)} Opt2={fmt_qps(oq)} H/DA32={fmt_ratio(hq, dq)}")

print()
print("=== CONCURRENT P99 C=32 AT MATCHED RECALL ===")
print(f"{'Recall':>7} | {'HNSW':>8} | {'DA R32':>8} | {'DA R64':>8} | {'Opt2':>8}")
for rc in checkpoints:
    hp = interp_val(hc, rc, 2)
    dp = interp_val(dc, rc, 2)
    d64p = interp_val(d64c, rc, 2)
    op = interp_val(oc, rc, 2)
    print(f"{rc:>7.3f} | {fmt_ms(hp)} | {fmt_ms(dp)} | {fmt_ms(d64p)} | {fmt_ms(op)}")
