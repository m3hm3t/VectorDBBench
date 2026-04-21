#!/usr/bin/env python3
"""Verify all comparison data and tables in main_no_prefetch_report.md against source JSONs."""

import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)  # benchmark/

def load_json(relpath):
    path = os.path.join(ROOT, relpath)
    with open(path) as f:
        return json.load(f)

# Load all source JSONs
nopf = load_json("results_main_no_prefetch/cohere_medium_1m/benchmark_results.json")
hnsw_data = load_json("results_hnsw_baseline/cohere_medium_1m/benchmark_results.json")
baseline = load_json("results_main_baseline_v2/cohere_medium_1m/benchmark_results.json")  # prefetch ON
opt4 = load_json("results_perf_opt_4/cohere_medium_1m/benchmark_results.json")

errors = []
warnings = []

def check(table_name, row_label, col_name, report_val, json_val, tolerance=0.01):
    """Check if report value matches JSON value within tolerance."""
    if abs(report_val - json_val) > tolerance * max(abs(json_val), 1):
        errors.append(f"  ERROR {table_name} | {row_label} | {col_name}: report={report_val}, json={json_val}, diff={report_val - json_val:.2f}")
    else:
        pass  # OK

def get_serial(index_data, sv):
    """Get median serial data for a search_param_value."""
    for r in index_data["search_results"]:
        if r["search_param_value"] == sv:
            return r["median"]
    return None

def get_concurrent(index_data, sv, c):
    """Get concurrent data for a search_param_value and concurrency level."""
    for r in index_data["concurrent_results"]:
        if r["search_param_value"] == sv:
            return r["concurrency"].get(str(c))
    return None

# ===== Shorthand =====
r32_nopf = nopf["indexes"]["diskann_r32_no_prefetch"]
r64_nopf = nopf["indexes"]["diskann_r64_no_prefetch"]
hnsw = hnsw_data["indexes"]["hnsw_m32"]
r32_pf = baseline["indexes"]["diskann_r32"]
opt4_r32 = opt4["indexes"]["diskann_r32"]

print("=" * 80)
print("VERIFICATION: main_no_prefetch_report.md vs source JSONs")
print("=" * 80)

# ===== Section 1: Build Metrics =====
print("\n--- Section 1: Build Metrics ---")
build_checks = [
    ("HNSW M=32", "Build Time", 254.9, hnsw["build_time_s"]),
    ("HNSW M=32", "Index Size GB", 3.81, hnsw["index_size_mb"] / 1024),
    ("DiskANN R=32 PF ON", "Build Time", 292.5, r32_pf["build_time_s"]),
    ("DiskANN R=32 PF ON", "Index Size GB", 3.98, r32_pf["index_size_mb"] / 1024),
    ("DiskANN R=32 PF OFF", "Build Time", 286.4, r32_nopf["build_time_s"]),
    ("DiskANN R=32 PF OFF", "Index Size GB", 3.98, r32_nopf["index_size_mb"] / 1024),
    ("DiskANN R=64 PF OFF", "Build Time", 443.4, r64_nopf["build_time_s"]),
    ("DiskANN R=64 PF OFF", "Index Size GB", 4.15, r64_nopf["index_size_mb"] / 1024),
]
for row, col, rpt, jsn in build_checks:
    check("Build Metrics", row, col, rpt, round(jsn, 2))
    print(f"  {row} | {col}: report={rpt}, json={round(jsn, 2)}")

# ===== Section 2.1: R=32 vs R=64 Serial =====
print("\n--- Section 2.1: DiskANN R=32 vs R=64 (Serial) ---")
# Report data (from table)
s21_data = [
    # (target, r32_qps, r32_sv, r32_recall, r64_qps, r64_sv, r64_recall, ratio)
    ("~0.95",  675, 30, 0.950,  650, 10, 0.943, 0.96),
    ("~0.97",  533, 50, 0.966,  525, 20, 0.970, 0.99),
    ("~0.98",  325, 100, 0.983,  431, 30, 0.981, 1.33),
    ("~0.99",  233, 150, 0.990,  319, 50, 0.989, 1.37),
    ("~0.993", 181, 200, 0.992,  186, 100, 0.993, 1.03),
    ("~0.995", 118, 300, 0.995,  124, 150, 0.997, 1.05),
    ("~0.996",  83, 400, 0.996,   55, 300, 0.999, 0.66),
]
for target, r32q, r32sv, r32r, r64q, r64sv, r64r, ratio in s21_data:
    m32 = get_serial(r32_nopf, r32sv)
    m64 = get_serial(r64_nopf, r64sv)
    check("S2.1", target, "R=32 QPS", r32q, m32["qps"])
    check("S2.1", target, "R=32 Recall", r32r, m32["recall"])
    check("S2.1", target, "R=64 QPS", r64q, m64["qps"])
    check("S2.1", target, "R=64 Recall", r64r, m64["recall"])
    calc_ratio = round(m64["qps"] / m32["qps"], 2)
    check("S2.1", target, "Ratio", ratio, calc_ratio)
    ok32 = "OK" if abs(r32q - m32["qps"]) < 2 else "MISMATCH"
    ok64 = "OK" if abs(r64q - m64["qps"]) < 2 else "MISMATCH"
    print(f"  {target}: R32={r32q} vs json={m32['qps']} [{ok32}], R64={r64q} vs json={m64['qps']} [{ok64}], Ratio={ratio} vs calc={calc_ratio}")

# ===== Section 2.2: HNSW vs DiskANN Serial =====
print("\n--- Section 2.2: HNSW vs DiskANN (Serial) ---")
def get_hnsw_serial(ef):
    return get_serial(hnsw, ef)

s22_data = [
    # (target, hnsw_qps, ef, r32_qps, r32_sv, r64_qps, r64_sv, r32_ratio, r64_ratio)
    ("~0.89",  1177, 10, 1005, 10,   None, None, 0.85, None),
    ("~0.94",   871, 20,  831, 20,    650,   10, 0.95, 0.75),
    ("~0.978",  583, 40,  407, 75,    431,   30, 0.70, 0.74),
    ("~0.987",  420, 64,  325, 100,   319,   50, 0.77, 0.76),
    ("~0.992",  290, 100, 233, 150,   237,   75, 0.80, 0.82),
    ("~0.994",  232, 128, 181, 200,   186,  100, 0.78, 0.80),
    ("~0.997",  159, 200, 118, 300,    90,  200, 0.74, 0.57),
    ("~0.999",   84, 400,  83, 400,    55,  300, 0.99, 0.65),
]
for target, hq, ef, r32q, r32sv, r64q, r64sv, r32r, r64r in s22_data:
    hm = get_hnsw_serial(ef)
    r32m = get_serial(r32_nopf, r32sv)
    check("S2.2", target, "HNSW QPS", hq, hm["qps"])
    check("S2.2", target, "R=32 QPS", r32q, r32m["qps"])
    calc_r32_ratio = round(r32m["qps"] / hm["qps"], 2)
    check("S2.2", target, "R=32 vs HNSW", r32r, calc_r32_ratio)
    line = f"  {target}: HNSW={hq} vs json={hm['qps']}, R32={r32q} vs json={r32m['qps']}, R32/HNSW={r32r} vs calc={calc_r32_ratio}"
    if r64q is not None:
        r64m = get_serial(r64_nopf, r64sv)
        check("S2.2", target, "R=64 QPS", r64q, r64m["qps"])
        calc_r64_ratio = round(r64m["qps"] / hm["qps"], 2)
        check("S2.2", target, "R=64 vs HNSW", r64r, calc_r64_ratio)
        line += f", R64={r64q} vs json={r64m['qps']}, R64/HNSW={r64r} vs calc={calc_r64_ratio}"
    print(line)

# ===== Section 2.3: Serial Latency =====
print("\n--- Section 2.3: Serial Latency (P50/P99) ---")
s23_data = [
    # (target, r32_sv, r32_p50, r32_p99, r64_sv, r64_p50, r64_p99, hnsw_ef, hnsw_p50, hnsw_p99)
    ("~0.89",   10, 0.97, 1.45, None, None, None,  10, 0.82, 1.36),
    ("~0.94",   20, 1.18, 1.74,   10, 1.51, 2.22,  20, 1.13, 1.72),
    ("~0.978",  75, 2.47, 3.15,   30, 2.31, 3.23,  40, 1.72, 2.49),
    ("~0.992", 150, 4.35, 5.52,   75, 4.23, 5.79, 100, 3.49, 4.74),
    ("~0.997", 300, 8.53, 12.02, 200, 11.05, 17.23, 200, 6.41, 8.55),
]
for row in s23_data:
    target = row[0]
    r32_sv, r32_p50, r32_p99 = row[1], row[2], row[3]
    r32m = get_serial(r32_nopf, r32_sv)
    check("S2.3", target, "R32 P50", r32_p50, r32m["p50_ms"])
    check("S2.3", target, "R32 P99", r32_p99, r32m["p99_ms"])
    line = f"  {target}: R32(sv={r32_sv}) P50={r32_p50} vs json={r32m['p50_ms']}, P99={r32_p99} vs json={r32m['p99_ms']}"

    if row[4] is not None:
        r64_sv, r64_p50, r64_p99 = row[4], row[5], row[6]
        r64m = get_serial(r64_nopf, r64_sv)
        check("S2.3", target, "R64 P50", r64_p50, r64m["p50_ms"])
        check("S2.3", target, "R64 P99", r64_p99, r64m["p99_ms"])
        line += f" | R64(sv={r64_sv}) P50={r64_p50} vs json={r64m['p50_ms']}, P99={r64_p99} vs json={r64m['p99_ms']}"

    hnsw_ef, hnsw_p50, hnsw_p99 = row[7], row[8], row[9]
    hm = get_hnsw_serial(hnsw_ef)
    check("S2.3", target, "HNSW P50", hnsw_p50, hm["p50_ms"])
    check("S2.3", target, "HNSW P99", hnsw_p99, hm["p99_ms"])
    line += f" | HNSW(ef={hnsw_ef}) P50={hnsw_p50} vs json={hm['p50_ms']}, P99={hnsw_p99} vs json={hm['p99_ms']}"
    print(line)

# ===== Section 3: Prefetch OFF vs ON =====
print("\n--- Section 3: Prefetch OFF vs ON (+ opt4) ---")
s3_svs = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]
s3_report = {
    10:  (1005, 826, 21.7, 959, 16.1, 0.890),
    20:  (831, 658, 26.3, 767, 16.6, 0.929),
    30:  (675, 555, 21.6, 660, 18.9, 0.949),
    50:  (533, 422, 26.3, 500, 18.5, 0.966),
    75:  (407, 325, 25.2, 383, 17.8, 0.976),
    100: (325, 264, 23.1, 312, 18.2, 0.983),
    150: (233, 185, 25.9, 221, 19.5, 0.990),
    200: (181, 144, 25.7, 170, 18.1, 0.992),
    300: (118, 93, 26.9, 112, 20.4, 0.995),
    400: (83, 67, 23.9, 80, 19.4, 0.996),
}
for sv in s3_svs:
    off_q, on_q, off_speedup, o4_q, o4_speedup, recall = s3_report[sv]
    nopf_m = get_serial(r32_nopf, sv)
    pf_m = get_serial(r32_pf, sv)
    o4_m = get_serial(opt4_r32, sv)
    
    check("S3", f"sv={sv}", "PF OFF QPS", off_q, nopf_m["qps"])
    check("S3", f"sv={sv}", "PF ON QPS", on_q, pf_m["qps"])
    check("S3", f"sv={sv}", "opt4 QPS", o4_q, o4_m["qps"])
    check("S3", f"sv={sv}", "Recall", recall, nopf_m["recall"], tolerance=0.002)
    
    calc_off_speedup = round((nopf_m["qps"] / pf_m["qps"] - 1) * 100, 1)
    calc_o4_speedup = round((o4_m["qps"] / pf_m["qps"] - 1) * 100, 1)
    
    ok_off = "OK" if abs(off_speedup - calc_off_speedup) < 1.0 else "MISMATCH"
    ok_o4 = "OK" if abs(o4_speedup - calc_o4_speedup) < 1.0 else "MISMATCH"
    
    print(f"  sv={sv}: OFF={off_q} vs json={nopf_m['qps']}, ON={on_q} vs json={pf_m['qps']}, "
          f"speedup={off_speedup}% vs calc={calc_off_speedup}% [{ok_off}] | "
          f"opt4={o4_q} vs json={o4_m['qps']}, o4_speedup={o4_speedup}% vs calc={calc_o4_speedup}% [{ok_o4}]")

# ===== Section 4.1: HNSW vs DiskANN Concurrent C=32 =====
print("\n--- Section 4.1: HNSW vs DiskANN Concurrent (C=32) ---")
s41_data = [
    # (target, hnsw_qps, ef, r32_qps, r32_sv, r64_qps, r64_sv, r32_ratio, r64_ratio)
    ("~0.89",  12027, 10, 11234,  10,  None, None, 0.93, None),
    ("~0.94",  11777, 20, 11069,  20, 11051,   10, 0.94, 0.94),
    ("~0.950",  None, None, 10736, 30,  None, None, None, None),
    ("~0.978", 11098, 40, 8641,   75,  9042,   30, 0.78, 0.82),
    ("~0.987",  9775, 64, 6954,  100,  7024,   50, 0.71, 0.72),
    ("~0.992",  7215, 100, 5449, 150,  5649,   75, 0.76, 0.78),
    ("~0.994",  5813, 128, 4107, 200,  4228,  100, 0.71, 0.73),
    ("~0.997",  4081, 200, 2600, 300,  1923,  200, 0.64, 0.47),
    ("~0.999",  2264, 400, 1787, 400,  1140,  300, 0.79, 0.50),
]
for target, hq, ef, r32q, r32sv, r64q, r64sv, r32r, r64r in s41_data:
    r32c = get_concurrent(r32_nopf, r32sv, 32)
    check("S4.1", target, "R=32 C=32 QPS", r32q, r32c["qps"])
    line = f"  {target}: R32={r32q} vs json={r32c['qps']}"
    
    if hq is not None:
        hc = get_concurrent(hnsw, ef, 32)
        check("S4.1", target, "HNSW C=32 QPS", hq, hc["qps"])
        calc_r32_ratio = round(r32c["qps"] / hc["qps"], 2)
        check("S4.1", target, "R32/HNSW", r32r, calc_r32_ratio)
        line = f"  {target}: HNSW={hq} vs json={hc['qps']}, R32={r32q} vs json={r32c['qps']}, ratio={r32r} vs calc={calc_r32_ratio}"
    
    if r64q is not None:
        r64c = get_concurrent(r64_nopf, r64sv, 32)
        check("S4.1", target, "R=64 C=32 QPS", r64q, r64c["qps"])
        line += f" | R64={r64q} vs json={r64c['qps']}"
        if hq is not None:
            hc = get_concurrent(hnsw, ef, 32)
            calc_r64_ratio = round(r64c["qps"] / hc["qps"], 2)
            check("S4.1", target, "R64/HNSW", r64r, calc_r64_ratio)
            line += f", ratio={r64r} vs calc={calc_r64_ratio}"
    print(line)

# ===== Section 4.2: R=32 vs R=64 Concurrent C=32 =====
print("\n--- Section 4.2: DiskANN R=32 vs R=64 Concurrent (C=32) ---")
s42_data = [
    # (target, r32_qps, r32_sv, r64_qps, r64_sv, ratio)
    ("~0.94",  11069,  20, 11051,  10, 1.00),
    ("~0.97",   9763,  50, 10107,  20, 1.04),
    ("~0.98",   6954, 100,  9042,  30, 1.30),
    ("~0.99",   5449, 150,  7024,  50, 1.29),
    ("~0.993",  4107, 200,  4228, 100, 1.03),
    ("~0.995",  2600, 300,  2764, 150, 1.06),
    ("~0.999",  1787, 400,  1140, 300, 0.64),
]
for target, r32q, r32sv, r64q, r64sv, ratio in s42_data:
    r32c = get_concurrent(r32_nopf, r32sv, 32)
    r64c = get_concurrent(r64_nopf, r64sv, 32)
    check("S4.2", target, "R=32 C=32", r32q, r32c["qps"])
    check("S4.2", target, "R=64 C=32", r64q, r64c["qps"])
    calc_ratio = round(r64c["qps"] / r32c["qps"], 2)
    check("S4.2", target, "Ratio", ratio, calc_ratio)
    print(f"  {target}: R32={r32q} vs json={r32c['qps']}, R64={r64q} vs json={r64c['qps']}, Ratio={ratio} vs calc={calc_ratio}")

# ===== Section 4.3: Concurrent Prefetch OFF vs ON C=32 =====
print("\n--- Section 4.3: Concurrent PF OFF vs ON (C=32) ---")
s43_data = {
    10:  (11234, 10295, 9.1),
    20:  (11069, 10402, 6.4),
    50:  (9763, 7967, 22.5),
    100: (6954, 5932, 17.2),
    200: (4107, 3435, 19.6),
    400: (1787, 1551, 15.2),
}
for sv, (off_q, on_q, speedup) in s43_data.items():
    nopf_c = get_concurrent(r32_nopf, sv, 32)
    pf_c = get_concurrent(r32_pf, sv, 32)
    check("S4.3", f"sv={sv}", "PF OFF C=32", off_q, nopf_c["qps"])
    check("S4.3", f"sv={sv}", "PF ON C=32", on_q, pf_c["qps"])
    calc_speedup = round((nopf_c["qps"] / pf_c["qps"] - 1) * 100, 1)
    ok = "OK" if abs(speedup - calc_speedup) < 1.0 else "MISMATCH"
    print(f"  sv={sv}: OFF={off_q} vs json={nopf_c['qps']}, ON={on_q} vs json={pf_c['qps']}, "
          f"speedup={speedup}% vs calc={calc_speedup}% [{ok}]")

# ===== Section 5.1: Main vs opt4 Serial =====
print("\n--- Section 5.1: Prefetch OFF (main) vs opt4 Serial ---")
s51_data = {
    10:  (1005, 959, 4.8, 0.890, 0.894),
    20:  (831, 767, 8.3, 0.929, 0.934),
    30:  (675, 660, 2.3, 0.950, 0.954),
    50:  (533, 500, 6.6, 0.966, 0.969),
    75:  (407, 383, 6.3, 0.976, 0.979),
    100: (325, 312, 4.1, 0.983, 0.983),
    150: (233, 221, 5.4, 0.990, 0.987),
    200: (181, 170, 6.5, 0.992, 0.991),
    300: (118, 112, 4.6, 0.995, 0.995),
    400: (83, 80, 4.1, 0.996, 0.996),
}
for sv, (nopf_q, o4_q, speedup, nopf_r, o4_r) in s51_data.items():
    nm = get_serial(r32_nopf, sv)
    om = get_serial(opt4_r32, sv)
    check("S5.1", f"sv={sv}", "PF OFF QPS", nopf_q, nm["qps"])
    check("S5.1", f"sv={sv}", "opt4 QPS", o4_q, om["qps"])
    check("S5.1", f"sv={sv}", "PF OFF Recall", nopf_r, nm["recall"], tolerance=0.002)
    check("S5.1", f"sv={sv}", "opt4 Recall", o4_r, om["recall"], tolerance=0.002)
    calc_speedup = round((nm["qps"] / om["qps"] - 1) * 100, 1)
    ok = "OK" if abs(speedup - calc_speedup) < 0.5 else "MISMATCH"
    print(f"  sv={sv}: NOPF={nopf_q} vs json={nm['qps']}, opt4={o4_q} vs json={om['qps']}, "
          f"speedup={speedup}% vs calc={calc_speedup}% [{ok}] | recall: {nopf_r} vs json={nm['recall']}, opt4: {o4_r} vs json={om['recall']}")

# ===== Section 5.2: Main vs opt4 Concurrent C=32 =====
print("\n--- Section 5.2: Prefetch OFF vs opt4 Concurrent (C=32) ---")
s52_data = {
    10:  (11234, 11034, 1.8),
    20:  (11069, 10959, 1.0),
    30:  (10736, 10689, 0.4),
    50:  (9763, 9746, 0.2),
    75:  (8641, 8023, 7.7),
    100: (6954, 6895, 0.9),
    150: (5449, 5417, 0.6),
    200: (4107, 4096, 0.3),
    300: (2600, 2626, -1.0),
    400: (1787, 1787, 0.0),
}
for sv, (nopf_q, o4_q, speedup) in s52_data.items():
    nc = get_concurrent(r32_nopf, sv, 32)
    oc = get_concurrent(opt4_r32, sv, 32)
    check("S5.2", f"sv={sv}", "PF OFF C=32", nopf_q, nc["qps"])
    check("S5.2", f"sv={sv}", "opt4 C=32", o4_q, oc["qps"])
    calc_speedup = round((nc["qps"] / oc["qps"] - 1) * 100, 1)
    ok = "OK" if abs(speedup - calc_speedup) < 0.5 else "MISMATCH"
    print(f"  sv={sv}: NOPF={nopf_q} vs json={nc['qps']}, opt4={o4_q} vs json={oc['qps']}, "
          f"speedup={speedup}% vs calc={calc_speedup}% [{ok}]")

# ===== Summary =====
print("\n" + "=" * 80)
if errors:
    print(f"FOUND {len(errors)} ERRORS:")
    for e in errors:
        print(e)
else:
    print("ALL CHECKS PASSED - No errors found!")
print("=" * 80)
