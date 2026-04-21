#!/usr/bin/env python3
"""
Comprehensive verification of main_no_prefetch_report.md
against all 4 source JSON files.

Checks every QPS, recall, latency, ratio, and speedup value in the report.
"""

import json
import math
import sys

HNSW_JSON = "../results_hnsw_baseline/cohere_medium_1m/benchmark_results.json"
MAIN_V2_JSON = "../results_main_baseline_v2/cohere_medium_1m/benchmark_results.json"
NOPF_JSON = "cohere_medium_1m/benchmark_results.json"
OPT4_JSON = "../results_perf_opt_4/cohere_medium_1m/benchmark_results.json"

errors = []
warnings = []

def load_json(path):
    with open(path) as f:
        return json.load(f)

def get_serial(index_data, sv):
    """Get median serial result for a given search param value."""
    for r in index_data["search_results"]:
        if r["search_param_value"] == sv:
            return r["median"]
    return None

def get_concurrent(index_data, sv, c=32):
    """Get concurrent result for a given search param value and concurrency."""
    if "concurrent_results" not in index_data:
        return None
    for r in index_data["concurrent_results"]:
        if r["search_param_value"] == sv:
            c_str = str(c)
            if c_str in r.get("concurrency", {}):
                return r["concurrency"][c_str]
    return None

def check_val(section, desc, report_val, json_val, tolerance=0.015):
    """Check if report value matches JSON within tolerance."""
    if json_val == 0:
        if report_val != 0:
            errors.append(f"  {section} {desc}: report={report_val}, json={json_val}")
        return
    diff = abs(report_val - json_val) / abs(json_val)
    if diff > tolerance:
        errors.append(f"  {section} {desc}: report={report_val}, json={json_val:.4f} (diff={diff*100:.1f}%)")

def check_ratio(section, desc, report_ratio, numerator, denominator, tolerance=0.02):
    """Check if ratio matches numerator/denominator."""
    if denominator == 0:
        errors.append(f"  {section} {desc}: denominator is 0")
        return
    expected = numerator / denominator
    diff = abs(report_ratio - expected) / abs(expected)
    if diff > tolerance:
        errors.append(f"  {section} {desc}: report={report_ratio:.2f}x, expected={expected:.2f}x (={numerator}/{denominator})")

def check_speedup(section, desc, report_pct, new_val, old_val, tolerance=1.0):
    """Check speedup percentage: (new - old) / old * 100."""
    if old_val == 0:
        errors.append(f"  {section} {desc}: old_val is 0")
        return
    expected = (new_val - old_val) / old_val * 100
    if abs(report_pct - expected) > tolerance:
        errors.append(f"  {section} {desc}: report={report_pct:+.1f}%, expected={expected:+.1f}% (new={new_val}, old={old_val})")


def main():
    hnsw_data = load_json(HNSW_JSON)
    main_v2_data = load_json(MAIN_V2_JSON)
    nopf_data = load_json(NOPF_JSON)
    opt4_data = load_json(OPT4_JSON)

    # Extract index data
    hnsw = hnsw_data["indexes"]["hnsw_m32"]
    pfon_r32 = main_v2_data["indexes"]["diskann_r32"]
    nopf_r32 = nopf_data["indexes"]["diskann_r32_no_prefetch"]
    nopf_r64 = nopf_data["indexes"]["diskann_r64_no_prefetch"]
    opt4_r32 = opt4_data["indexes"]["diskann_r32"]

    print("=" * 70)
    print("REPORT VERIFICATION: main_no_prefetch_report.md")
    print("=" * 70)

    # ============================================================
    # SECTION 1: Build Metrics
    # ============================================================
    print("\n--- Section 1: Build Metrics ---")
    
    # HNSW build time and index size
    check_val("S1", "HNSW build_time", 254.9, hnsw["build_time_s"])
    check_val("S1", "HNSW index_size_gb", 3.81, hnsw["index_size_bytes"] / (1024**3))
    
    # DiskANN R=32 prefetch ON
    check_val("S1", "R32 pfON build_time", 292.5, pfon_r32["build_time_s"])
    check_val("S1", "R32 pfON index_size_gb", 3.98, pfon_r32["index_size_bytes"] / (1024**3))
    
    # DiskANN R=32 prefetch OFF
    check_val("S1", "R32 nopf build_time", 286.4, nopf_r32["build_time_s"])
    check_val("S1", "R32 nopf index_size_gb", 3.98, nopf_r32["index_size_bytes"] / (1024**3))
    
    # DiskANN R=64 prefetch OFF
    check_val("S1", "R64 nopf build_time", 443.4, nopf_r64["build_time_s"])
    check_val("S1", "R64 nopf index_size_gb", 4.15, nopf_r64["index_size_bytes"] / (1024**3))

    # ============================================================
    # SECTION 2.1: DiskANN R=32 vs R=64 (Serial)
    # ============================================================
    print("\n--- Section 2.1: DiskANN R=32 vs R=64 (Serial) ---")
    
    # Table rows: [target_recall, r32_sv, r32_qps, r32_recall, r64_sv, r64_qps, r64_recall, ratio]
    s21_rows = [
        ("~0.95",  30,  675, 0.950,  10, 650, 0.943, 1.04),
        ("~0.97",  50,  533, 0.966,  20, 525, 0.970, 1.01),
        ("~0.98",  100, 325, 0.983,  30, 431, 0.981, 0.75),
        ("~0.99",  150, 233, 0.990,  50, 319, 0.989, 0.73),
        ("~0.993", 200, 181, 0.992, 100, 186, 0.993, 0.97),
        ("~0.995", 300, 118, 0.995, 150, 124, 0.997, 0.95),
        ("~0.996+", 400, 83, 0.996, 300, 55, 0.999, 1.51),
    ]
    
    for row in s21_rows:
        target, r32_sv, r32_qps, r32_recall, r64_sv, r64_qps, r64_recall, ratio = row
        
        r32_json = get_serial(nopf_r32, r32_sv)
        r64_json = get_serial(nopf_r64, r64_sv)
        
        if r32_json:
            check_val(f"S2.1 {target}", f"R=32 sv={r32_sv} QPS", r32_qps, r32_json["qps"])
            check_val(f"S2.1 {target}", f"R=32 sv={r32_sv} recall", r32_recall, r32_json["recall"])
        else:
            errors.append(f"  S2.1 {target}: R=32 sv={r32_sv} not found in JSON")
        
        if r64_json:
            check_val(f"S2.1 {target}", f"R=64 sv={r64_sv} QPS", r64_qps, r64_json["qps"])
            check_val(f"S2.1 {target}", f"R=64 sv={r64_sv} recall", r64_recall, r64_json["recall"])
        else:
            errors.append(f"  S2.1 {target}: R=64 sv={r64_sv} not found in JSON")
        
        # Ratio is R=32/R=64
        if r32_json and r64_json:
            check_ratio(f"S2.1 {target}", "R=32/R=64 ratio", ratio, r32_qps, r64_qps)

    # ============================================================
    # SECTION 2.2: HNSW vs DiskANN (Serial)
    # ============================================================
    print("\n--- Section 2.2: HNSW vs DiskANN (Serial) ---")
    
    # Table rows: [target_recall, hnsw_ef, hnsw_qps, r32_sv, r32_qps, r64_sv, r64_qps, hnsw_r32_ratio, hnsw_r64_ratio]
    # "-" means not present
    s22_rows = [
        ("~0.89",  10,  1177, 10,  1005, None, None,  1.17, None),
        ("~0.94",  20,   871, 20,   831,   10,  650,  1.05, 1.34),
        ("~0.95",  None, None, 30,  675,  None, None,  None, None),
        ("~0.978", 40,   583, 75,   407,   30,  431,  1.43, 1.35),
        ("~0.987", 64,   420, 100,  325,   50,  319,  1.29, 1.32),
        ("~0.992", 100,  290, 150,  233,   75,  237,  1.25, 1.22),
        ("~0.994", 128,  232, 200,  181,  100,  186,  1.28, 1.25),
        ("~0.997", 200,  159, 300,  118,  200,   90,  1.35, 1.76),
    ]
    
    for row in s22_rows:
        target, h_ef, h_qps, r32_sv, r32_qps, r64_sv, r64_qps, h_r32, h_r64 = row
        
        if h_ef is not None:
            h_json = get_serial(hnsw, h_ef)
            if h_json:
                check_val(f"S2.2 {target}", f"HNSW ef={h_ef} QPS", h_qps, h_json["qps"])
            else:
                errors.append(f"  S2.2 {target}: HNSW ef={h_ef} not found in JSON")
        
        if r32_sv is not None and r32_qps is not None:
            r32_json = get_serial(nopf_r32, r32_sv)
            if r32_json:
                check_val(f"S2.2 {target}", f"R=32 sv={r32_sv} QPS", r32_qps, r32_json["qps"])
            else:
                errors.append(f"  S2.2 {target}: R=32 sv={r32_sv} not found in JSON")
        
        if r64_sv is not None and r64_qps is not None:
            r64_json = get_serial(nopf_r64, r64_sv)
            if r64_json:
                check_val(f"S2.2 {target}", f"R=64 sv={r64_sv} QPS", r64_qps, r64_json["qps"])
            else:
                errors.append(f"  S2.2 {target}: R=64 sv={r64_sv} not found in JSON")
        
        # Check HNSW/R=32 ratio
        if h_r32 is not None and h_qps is not None and r32_qps is not None:
            check_ratio(f"S2.2 {target}", "HNSW/R=32 ratio", h_r32, h_qps, r32_qps)
        
        # Check HNSW/R=64 ratio
        if h_r64 is not None and h_qps is not None and r64_qps is not None:
            check_ratio(f"S2.2 {target}", "HNSW/R=64 ratio", h_r64, h_qps, r64_qps)

    # ============================================================
    # SECTION 2.3: Serial Latency
    # ============================================================
    print("\n--- Section 2.3: Serial Latency ---")
    
    # Table rows: [target_recall, r32_sv, r32_p50, r32_p99, r64_sv, r64_p50, r64_p99, hnsw_ef, h_p50, h_p99]
    s23_rows = [
        ("~0.89",  10,  0.97, 1.45, None, None,  None, 10,  0.82, 1.36),
        ("~0.94",  20,  1.18, 1.74,   10, 1.51,  2.22, 20,  1.13, 1.72),
        ("~0.978", 75,  2.47, 3.15,   30, 2.31,  3.23, 40,  1.72, 2.49),
        ("~0.992", 150, 4.35, 5.52,   75, 4.23,  5.79, 100, 3.49, 4.74),
        ("~0.997", 300, 8.53, 12.02, 200, 11.05, 17.23, 200, 6.41, 8.55),
    ]
    
    for row in s23_rows:
        target, r32_sv, r32_p50, r32_p99, r64_sv, r64_p50, r64_p99, h_ef, h_p50, h_p99 = row
        
        r32_json = get_serial(nopf_r32, r32_sv)
        if r32_json:
            check_val(f"S2.3 {target}", f"R=32 sv={r32_sv} P50", r32_p50, r32_json["p50_ms"])
            check_val(f"S2.3 {target}", f"R=32 sv={r32_sv} P99", r32_p99, r32_json["p99_ms"])
        
        if r64_sv is not None:
            r64_json = get_serial(nopf_r64, r64_sv)
            if r64_json:
                check_val(f"S2.3 {target}", f"R=64 sv={r64_sv} P50", r64_p50, r64_json["p50_ms"])
                check_val(f"S2.3 {target}", f"R=64 sv={r64_sv} P99", r64_p99, r64_json["p99_ms"])
        
        h_json = get_serial(hnsw, h_ef)
        if h_json:
            check_val(f"S2.3 {target}", f"HNSW ef={h_ef} P50", h_p50, h_json["p50_ms"])
            check_val(f"S2.3 {target}", f"HNSW ef={h_ef} P99", h_p99, h_json["p99_ms"])

    # ============================================================
    # SECTION 3: Prefetch OFF vs ON (R=32)
    # ============================================================
    print("\n--- Section 3: Prefetch OFF vs ON ---")
    
    # Table rows: [sv, nopf_qps, pfon_qps, off_speedup, opt4_qps, opt4_speedup, recall]
    s3_rows = [
        (10,  1005, 826, 21.7, 959, 16.1, 0.890),
        (20,   831, 658, 26.3, 767, 16.6, 0.929),
        (30,   675, 555, 21.6, 660, 18.9, 0.949),
        (50,   533, 422, 26.3, 500, 18.5, 0.966),
        (75,   407, 325, 25.2, 383, 17.8, 0.976),
        (100,  325, 264, 23.1, 312, 18.2, 0.983),
        (150,  233, 185, 25.9, 221, 19.5, 0.990),
        (200,  181, 144, 25.7, 170, 18.1, 0.992),
        (300,  118,  93, 26.9, 112, 20.4, 0.995),
        (400,   83,  67, 23.9,  80, 19.4, 0.996),
    ]
    
    for row in s3_rows:
        sv, nopf_qps, pfon_qps, off_speedup, o4_qps, o4_speedup, recall = row
        
        nopf_json = get_serial(nopf_r32, sv)
        pfon_json = get_serial(pfon_r32, sv)
        o4_json = get_serial(opt4_r32, sv)
        
        if nopf_json:
            check_val(f"S3 sv={sv}", "NoPF QPS", nopf_qps, nopf_json["qps"])
            check_val(f"S3 sv={sv}", "NoPF recall", recall, nopf_json["recall"], tolerance=0.005)
        
        if pfon_json:
            check_val(f"S3 sv={sv}", "PfON QPS", pfon_qps, pfon_json["qps"])
        
        if o4_json:
            check_val(f"S3 sv={sv}", "opt4 QPS", o4_qps, o4_json["qps"])
        
        # Check OFF speedup: (nopf - pfon) / pfon * 100
        check_speedup(f"S3 sv={sv}", "OFF speedup", off_speedup, nopf_qps, pfon_qps)
        
        # Check opt4 speedup: (opt4 - pfon) / pfon * 100
        check_speedup(f"S3 sv={sv}", "opt4 speedup", o4_speedup, o4_qps, pfon_qps)

    # ============================================================
    # SECTION 4.1: HNSW vs DiskANN Concurrent
    # ============================================================
    print("\n--- Section 4.1: HNSW vs DiskANN Concurrent ---")
    
    # Table rows: [target_recall, hnsw_ef, hnsw_qps, r32_sv, r32_qps, r64_sv, r64_qps, h_r32, h_r64]
    s41_rows = [
        ("~0.89",  10,  12027, 10,  11234, None, None,  1.07, None),
        ("~0.94",  20,  11777, 20,  11069,   10, 11051, 1.06, 1.07),
        ("~0.950", None, None, 30,  10736,  None, None,  None, None),
        ("~0.978", 40,  11098, 75,   8641,   30,  9042, 1.28, 1.23),
        ("~0.987", 64,   9775, 100,  6954,   50,  7024, 1.41, 1.39),
        ("~0.992", 100,  7215, 150,  5449,   75,  5649, 1.32, 1.28),
        ("~0.994", 128,  5813, 200,  4107,  100,  4228, 1.42, 1.38),
        ("~0.997", 200,  4081, 300,  2600,  200,  1923, 1.57, 2.12),
    ]
    
    for row in s41_rows:
        target, h_ef, h_qps, r32_sv, r32_qps, r64_sv, r64_qps, h_r32, h_r64 = row
        
        if h_ef is not None:
            h_json = get_concurrent(hnsw, h_ef)
            if h_json:
                check_val(f"S4.1 {target}", f"HNSW ef={h_ef} C=32 QPS", h_qps, h_json["qps"])
            else:
                errors.append(f"  S4.1 {target}: HNSW ef={h_ef} concurrent not found in JSON")
        
        if r32_sv is not None and r32_qps is not None:
            r32_json = get_concurrent(nopf_r32, r32_sv)
            if r32_json:
                check_val(f"S4.1 {target}", f"R=32 sv={r32_sv} C=32 QPS", r32_qps, r32_json["qps"])
            else:
                errors.append(f"  S4.1 {target}: R=32 sv={r32_sv} concurrent not found in JSON")
        
        if r64_sv is not None and r64_qps is not None:
            r64_json = get_concurrent(nopf_r64, r64_sv)
            if r64_json:
                check_val(f"S4.1 {target}", f"R=64 sv={r64_sv} C=32 QPS", r64_qps, r64_json["qps"])
            else:
                errors.append(f"  S4.1 {target}: R=64 sv={r64_sv} concurrent not found in JSON")
        
        # Check HNSW/R=32 ratio
        if h_r32 is not None and h_qps is not None and r32_qps is not None:
            check_ratio(f"S4.1 {target}", "HNSW/R=32 ratio", h_r32, h_qps, r32_qps)
        
        # Check HNSW/R=64 ratio
        if h_r64 is not None and h_qps is not None and r64_qps is not None:
            check_ratio(f"S4.1 {target}", "HNSW/R=64 ratio", h_r64, h_qps, r64_qps)

    # ============================================================
    # SECTION 4.2: DiskANN R=32 vs R=64 Concurrent
    # ============================================================
    print("\n--- Section 4.2: DiskANN R=32 vs R=64 Concurrent ---")
    
    # Table rows: [target_recall, r32_sv, r32_qps, r64_sv, r64_qps, ratio]
    s42_rows = [
        ("~0.94",  20,  11069, 10,  11051, 1.00),
        ("~0.97",  50,   9763, 20,  10107, 0.97),
        ("~0.98",  100,  6954, 30,   9042, 0.77),
        ("~0.99",  150,  5449, 50,   7024, 0.78),
        ("~0.993", 200,  4107, 100,  4228, 0.97),
        ("~0.995", 300,  2600, 150,  2764, 0.94),
        ("~0.996+", 400, 1787, 300,  1140, 1.57),
    ]
    
    for row in s42_rows:
        target, r32_sv, r32_qps, r64_sv, r64_qps, ratio = row
        
        r32_json = get_concurrent(nopf_r32, r32_sv)
        r64_json = get_concurrent(nopf_r64, r64_sv)
        
        if r32_json:
            check_val(f"S4.2 {target}", f"R=32 sv={r32_sv} C=32 QPS", r32_qps, r32_json["qps"])
        else:
            errors.append(f"  S4.2 {target}: R=32 sv={r32_sv} concurrent not found in JSON")
        
        if r64_json:
            check_val(f"S4.2 {target}", f"R=64 sv={r64_sv} C=32 QPS", r64_qps, r64_json["qps"])
        else:
            errors.append(f"  S4.2 {target}: R=64 sv={r64_sv} concurrent not found in JSON")
        
        # Ratio is R=32/R=64
        check_ratio(f"S4.2 {target}", "R=32/R=64 ratio", ratio, r32_qps, r64_qps)

    # ============================================================
    # SECTION 4.3: Concurrent Prefetch OFF vs ON (R=32)
    # ============================================================
    print("\n--- Section 4.3: Concurrent Prefetch OFF vs ON ---")
    
    # Table rows: [sv, nopf_qps, pfon_qps, speedup_pct]
    s43_rows = [
        (10,  11234, 10295,  9.1),
        (20,  11069, 10402,  6.4),
        (50,   9763,  7967, 22.5),
        (100,  6954,  5932, 17.2),
        (200,  4107,  3435, 19.6),
        (400,  1787,  1551, 15.2),
    ]
    
    for row in s43_rows:
        sv, nopf_qps, pfon_qps, speedup = row
        
        nopf_json = get_concurrent(nopf_r32, sv)
        pfon_json = get_concurrent(pfon_r32, sv)
        
        if nopf_json:
            check_val(f"S4.3 sv={sv}", "NoPF C=32 QPS", nopf_qps, nopf_json["qps"])
        
        if pfon_json:
            check_val(f"S4.3 sv={sv}", "PfON C=32 QPS", pfon_qps, pfon_json["qps"])
        
        check_speedup(f"S4.3 sv={sv}", "OFF speedup", speedup, nopf_qps, pfon_qps)

    # ============================================================
    # SECTION 5.1: Serial NoPF vs opt4
    # ============================================================
    print("\n--- Section 5.1: Prefetch OFF vs opt4 (Serial) ---")
    
    # Table rows: [sv, nopf_qps, opt4_qps, speedup, nopf_recall, opt4_recall]
    s51_rows = [
        (10,  1005, 959, 4.8, 0.890, 0.894),
        (20,   831, 767, 8.3, 0.929, 0.934),
        (30,   675, 660, 2.3, 0.950, 0.954),
        (50,   533, 500, 6.6, 0.966, 0.969),
        (75,   407, 383, 6.3, 0.976, 0.979),
        (100,  325, 312, 4.1, 0.983, 0.983),
        (150,  233, 221, 5.4, 0.990, 0.987),
        (200,  181, 170, 6.5, 0.992, 0.991),
        (300,  118, 112, 4.6, 0.995, 0.995),
        (400,   83,  80, 4.1, 0.996, 0.996),
    ]
    
    for row in s51_rows:
        sv, nopf_qps, o4_qps, speedup, nopf_recall, o4_recall = row
        
        nopf_json = get_serial(nopf_r32, sv)
        o4_json = get_serial(opt4_r32, sv)
        
        if nopf_json:
            check_val(f"S5.1 sv={sv}", "NoPF QPS", nopf_qps, nopf_json["qps"])
            check_val(f"S5.1 sv={sv}", "NoPF recall", nopf_recall, nopf_json["recall"], tolerance=0.005)
        
        if o4_json:
            check_val(f"S5.1 sv={sv}", "opt4 QPS", o4_qps, o4_json["qps"])
            check_val(f"S5.1 sv={sv}", "opt4 recall", o4_recall, o4_json["recall"], tolerance=0.005)
        
        # Speedup: (nopf - opt4) / opt4 * 100
        check_speedup(f"S5.1 sv={sv}", "NoPF vs opt4", speedup, nopf_qps, o4_qps)

    # ============================================================
    # SECTION 5.2: Concurrent NoPF vs opt4
    # ============================================================
    print("\n--- Section 5.2: Prefetch OFF vs opt4 (Concurrent) ---")
    
    # Table rows: [sv, nopf_qps, opt4_qps, speedup]
    s52_rows = [
        (10,  11234, 11034, 1.8),
        (20,  11069, 10959, 1.0),
        (30,  10736, 10689, 0.4),
        (50,   9763,  9746, 0.2),
        (75,   8641,  8023, 7.7),
        (100,  6954,  6895, 0.9),
        (150,  5449,  5417, 0.6),
        (200,  4107,  4096, 0.3),
        (300,  2600,  2626, -1.0),
        (400,  1787,  1787, 0.0),
    ]
    
    for row in s52_rows:
        sv, nopf_qps, o4_qps, speedup = row
        
        nopf_json = get_concurrent(nopf_r32, sv)
        o4_json = get_concurrent(opt4_r32, sv)
        
        if nopf_json:
            check_val(f"S5.2 sv={sv}", "NoPF C=32 QPS", nopf_qps, nopf_json["qps"])
        
        if o4_json:
            check_val(f"S5.2 sv={sv}", "opt4 C=32 QPS", o4_qps, o4_json["qps"])
        
        # Speedup: (nopf - opt4) / opt4 * 100
        check_speedup(f"S5.2 sv={sv}", "NoPF vs opt4 C=32", speedup, nopf_qps, o4_qps)

    # ============================================================
    # CROSS-CHECK: S3 recall column should match nopf recall (not opt4 or pfon)
    # ============================================================
    print("\n--- Cross-check: S3 recall column ---")
    for sv in [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]:
        nopf_json = get_serial(nopf_r32, sv)
        pfon_json = get_serial(pfon_r32, sv)
        if nopf_json and pfon_json:
            recall_diff = abs(nopf_json["recall"] - pfon_json["recall"])
            if recall_diff > 0.005:
                warnings.append(f"  S3 sv={sv}: nopf recall={nopf_json['recall']:.4f} vs pfon recall={pfon_json['recall']:.4f} (diff={recall_diff:.4f})")

    # ============================================================
    # SPECIAL CHECK: R=64 data from nopf JSON
    # ============================================================
    print("\n--- Cross-check: R=64 recall values used in S2.2 ---")
    # Verify the R=64 sv values used to match HNSW recall 
    r64_svs_used = [(10, "~0.94"), (30, "~0.978"), (50, "~0.987"), (75, "~0.992"), (100, "~0.994"), (200, "~0.997")]
    for sv, target in r64_svs_used:
        r64_json = get_serial(nopf_r64, sv)
        if r64_json:
            print(f"  R=64 sv={sv} ({target}): recall={r64_json['recall']:.4f}, QPS={r64_json['qps']:.1f}")

    # ============================================================
    # SUMMARY
    # ============================================================
    print("\n" + "=" * 70)
    if errors:
        print(f"ERRORS FOUND: {len(errors)}")
        for e in errors:
            print(e)
    else:
        print("NO ERRORS FOUND - all values match source JSONs")
    
    if warnings:
        print(f"\nWARNINGS: {len(warnings)}")
        for w in warnings:
            print(w)
    
    print("=" * 70)
    return len(errors)


if __name__ == "__main__":
    sys.exit(main())
