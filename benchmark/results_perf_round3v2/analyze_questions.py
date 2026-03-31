#!/usr/bin/env python3
"""Analyze Round 3v2 data to answer three specific questions."""

import json
import os

RESULTS = "/root/VectorDBBench/benchmark/results_perf_round3v2"

# Load all JSON data
with open(f"{RESULTS}/phase2_cpu_decomposition.json") as f:
    phase2 = json.load(f)
with open(f"{RESULTS}/phase3_buffer_accounting.json") as f:
    phase3 = json.load(f)
with open(f"{RESULTS}/phase4_k_variation.json") as f:
    phase4 = json.load(f)
with open(f"{RESULTS}/phase5_extension_hotspots.json") as f:
    phase5 = json.load(f)

print("=" * 80)
print("QUESTION 1: Buffer lock overhead visibility")
print("=" * 80)
print()
print("Phase 2 subcategory data shows buffer lock overhead explicitly:")
print()
for cfg in ["diskann_r32_sv150", "diskann_r32_sv400", "diskann_r64_sv75", "diskann_r64_sv200"]:
    d = phase2[cfg]
    total = d["total_samples"]
    sub = d["subcategories"]
    # Buffer-related subcategories
    lwlock = sub.get("EXTENSION::search_buffer_lwlock", 0)
    prefetch = sub.get("EXTENSION::search_buffer_prefetch", 0)
    read_data = sub.get("EXTENSION::search_buffer_read_data", 0)
    read_nbrs = sub.get("EXTENSION::search_buffer_read_neighbors", 0)
    release = sub.get("EXTENSION::search_buffer_release", 0)
    
    all_buffer = prefetch + read_data + read_nbrs + release + lwlock
    
    print(f"  {cfg}:")
    print(f"    search_buffer_lwlock:          {lwlock/total*100:5.1f}%  ({lwlock:>15,} samples)")
    print(f"    search_buffer_prefetch:        {prefetch/total*100:5.1f}%  ({prefetch:>15,} samples) [includes BufTableLookup→hash_search]")
    print(f"    search_buffer_read_data:       {read_data/total*100:5.1f}%  ({read_data:>15,} samples) [ReadBuffer → pins + LWLock inside]")
    print(f"    search_buffer_read_neighbors:  {read_nbrs/total*100:5.1f}%  ({read_nbrs:>15,} samples) [ReadBuffer for neighbor pages]")
    print(f"    search_buffer_release:         {release/total*100:5.1f}%  ({release:>15,} samples) [UnlockReleaseBuffer → unpin + LWLock]")
    print(f"    TOTAL buffer operations:       {all_buffer/total*100:5.1f}%")
    print()

# Now analyze the folded stacks for LWLock-specific functions
print("  Folded-stack analysis — LWLock functions in DiskANN vs HNSW:")
for tag, fname in [
    ("diskann_r32_sv150", "folded_cpuclock_diskann_r32_sv150.txt"),
    ("diskann_r64_sv200", "folded_cpuclock_diskann_r64_sv200.txt"),
    ("hnsw_m32_ef200", "folded_cpuclock_hnsw_m32_ef200.txt"),
]:
    fpath = f"{RESULTS}/{fname}"
    total_samples = 0
    lwlock_samples = 0
    pin_samples = 0
    lockbuf_samples = 0
    readbuf_samples = 0
    buftable_samples = 0
    
    with open(fpath) as f:
        for line in f:
            parts = line.rstrip().rsplit(" ", 1)
            if len(parts) != 2:
                continue
            stack, count = parts[0], int(parts[1])
            total_samples += count
            if "LWLock" in stack or "lwlock" in stack:
                lwlock_samples += count
            if "PinBuffer" in stack or "UnpinBuffer" in stack:
                pin_samples += count
            if "LockBuffer" in stack:
                lockbuf_samples += count
            if "ReadBuffer" in stack:
                readbuf_samples += count
            if "BufTableLookup" in stack or "hash_search" in stack:
                buftable_samples += count
    
    print(f"  {tag}: (total {total_samples:,} samples)")
    print(f"    LWLock functions:    {lwlock_samples:>8,} ({lwlock_samples/total_samples*100:.2f}%)")
    print(f"    PinBuffer/Unpin:     {pin_samples:>8,} ({pin_samples/total_samples*100:.2f}%)")
    print(f"    LockBuffer:          {lockbuf_samples:>8,} ({lockbuf_samples/total_samples*100:.2f}%)")
    print(f"    ReadBuffer:          {readbuf_samples:>8,} ({readbuf_samples/total_samples*100:.2f}%)")
    print(f"    BufTable/hash:       {buftable_samples:>8,} ({buftable_samples/total_samples*100:.2f}%)")
    print()

print()
print("=" * 80)
print("QUESTION 2: amgettuple call count — HNSW vs DiskANN")
print("=" * 80)
print()

# Analyze folded stacks for amgettuple appearances
print("  From folded stacks — amgettuple presence:")
for tag, fname in [
    ("diskann_r32_sv150", "folded_cpuclock_diskann_r32_sv150.txt"),
    ("diskann_r64_sv200", "folded_cpuclock_diskann_r64_sv200.txt"),
    ("hnsw_m32_ef200", "folded_cpuclock_hnsw_m32_ef200.txt"),
]:
    fpath = f"{RESULTS}/{fname}"
    total_samples = 0
    amgettuple_samples = 0
    amgettuple_stacks = 0
    
    with open(fpath) as f:
        for line in f:
            parts = line.rstrip().rsplit(" ", 1)
            if len(parts) != 2:
                continue
            stack, count = parts[0], int(parts[1])
            total_samples += count
            if "amgettuple" in stack.lower() or "index_getnext" in stack.lower():
                amgettuple_samples += count
                amgettuple_stacks += 1
    
    print(f"  {tag}:")
    print(f"    Stacks containing amgettuple/index_getnext: {amgettuple_stacks}")
    print(f"    Samples in those stacks: {amgettuple_samples:,} ({amgettuple_samples/total_samples*100:.1f}%)")
    print()

# Phase 3 data tells us about buffers per query which is proportional to amgettuple work
print("  From Phase 3 — Per-query execution breakdown (K=10 for all):")
for cfg in ["diskann_r32_sv150", "diskann_r32_sv400", "diskann_r64_sv75", "diskann_r64_sv200", "hnsw_m32_ef200"]:
    d = phase3[cfg]
    agg = d["aggregate"]
    num_q = agg["num_queries"]
    bufs = agg["total_shared_hit"]["mean"]
    exec_ms = agg["exec_time_ms"]["mean"]
    idx_ms = agg["index_time_ms"]["mean"]
    plan_ms = agg["planning_time_ms"]["mean"]
    recall = agg["recall"]
    idx_used = list(agg["index_used"].keys())[0]
    
    print(f"  {cfg}: K=10, recall={recall:.3f}")
    print(f"    exec={exec_ms:.2f}ms, index_scan={idx_ms:.2f}ms, planning={plan_ms:.3f}ms")
    print(f"    bufs/query={bufs:.0f}, bufs/ms={bufs/idx_ms:.0f}")
    print(f"    index: {idx_used}")
    print()

# Phase 4 K-variation shows how amgettuple cost scales with K
print("  From Phase 4 — K-variation reveals amgettuple call pattern:")
for cfg in ["diskann_r64_sv200", "diskann_r32_sv400"]:
    d = phase4[cfg]
    fit = d["linear_fit"]
    print(f"  {cfg}:")
    print(f"    fixed_cost={fit['latency_fixed_ms']:.2f}ms, marginal={fit['latency_marginal_ms_per_k']:.3f}ms/K")
    print(f"    buf_fixed={fit['buffer_fixed']:.0f}, buf_marginal={fit['buffer_marginal_per_k']:.1f}/K")
    for k_str, kd in sorted(d["k_results"].items(), key=lambda x: int(x[0])):
        lat = kd["latency_mean_ms"]
        bufs = kd["buffer_mean"]
        recall = kd["recall"]
        print(f"    K={int(k_str):>2}: lat={lat:.2f}ms, bufs={bufs:.0f}, recall={recall:.3f}")
    print()

print()
print("=" * 80)
print("QUESTION 3: Integration vs Algorithm overhead separation")
print("=" * 80)
print()

# Use Phase 2 subcategories to separate integration from algorithm
print("  Phase 2 subcategories naturally separate integration vs algorithm:")
print()
print("  Legend:")
print("    ALGORITHM = pure graph traversal logic (distance computation, priority queue,")
print("                visited set, neighbor processing)")
print("    INTEGRATION = PG buffer manager calls from extension code (ReadBuffer,")
print("                  PrefetchBuffer, UnlockReleaseBuffer, LWLock), FFI overhead,")
print("                  pgrx scaffolding, setup/teardown, telemetry")
print("    PG = PostgreSQL overhead (parser, planner, executor, reorder/TOAST)")
print()

for cfg in ["diskann_r32_sv150", "diskann_r32_sv400", "diskann_r64_sv75", "diskann_r64_sv200", "hnsw_m32_ef200"]:
    d = phase2[cfg]
    total = d["total_samples"]
    sub = d["subcategories"]
    
    # ALGORITHM subcategories (distance computation + data structure operations)
    algo_keys = [
        "CORE::search_priority_queue",
        "CORE::search_visited_set", 
        "CORE::search_pq_realloc",
        "EXTENSION::search_next_results",       # includes distance computation in search loop
        "EXTENSION::search_get_neighbors_logic", # graph traversal logic
        "EXTENSION::search_id_convert",
    ]
    
    # INTEGRATION subcategories (PG buffer mgr, FFI, pgrx, setup/teardown)
    integration_keys = [
        "EXTENSION::search_buffer_prefetch",
        "EXTENSION::search_buffer_read_data",
        "EXTENSION::search_buffer_read_neighbors",
        "EXTENSION::search_buffer_release",
        "EXTENSION::search_buffer_lwlock",
        "EXTENSION::search_ffi_sigsetjmp",
        "EXTENSION::search_ffi_thread_check",
        "EXTENSION::search_other_amgettuple",
        "EXTENSION::search_paged_init",
        "EXTENSION::search_neighbor_list_realloc",
        "EXTENSION::search_vector_convert",
        "EXTENSION::search_tokio_rng",
        "EXTENSION::search_tokio_guard",
        "EXTENSION::pg_memctx_extension",
        "EXTENSION::setup_other",
        "EXTENSION::setup_param_init",
        "EXTENSION::setup_memory_alloc",
        "EXTENSION::teardown_telemetry",
        "EXTENSION::teardown_other",
    ]
    
    # PG overhead
    pg_keys = [k for k in sub.keys() if k.startswith("PG::")]
    other_keys = [k for k in sub.keys() if k.startswith("OTHER::")]
    
    algo_samples = sum(sub.get(k, 0) for k in algo_keys)
    integ_samples = sum(sub.get(k, 0) for k in integration_keys)
    pg_samples = sum(sub.get(k, 0) for k in pg_keys)
    other_samples = sum(sub.get(k, 0) for k in other_keys)
    
    # Check for uncategorized extension samples
    all_ext_keys = [k for k in sub.keys() if k.startswith("EXTENSION::")]
    all_ext = sum(sub.get(k, 0) for k in all_ext_keys)
    classified_ext = sum(sub.get(k, 0) for k in algo_keys if k.startswith("EXTENSION::")) + integ_samples
    unclassified_ext = all_ext - classified_ext
    
    all_core_keys = [k for k in sub.keys() if k.startswith("CORE::")]
    all_core = sum(sub.get(k, 0) for k in all_core_keys)
    classified_core = sum(sub.get(k, 0) for k in algo_keys if k.startswith("CORE::"))
    unclassified_core = all_core - classified_core
    
    print(f"  {cfg} ({d['qps']:.0f} QPS, {d['latency_mean_ms']:.1f}ms):")
    print(f"    ALGORITHM:    {algo_samples/total*100:5.1f}%  ({algo_samples:>15,} samples)")
    print(f"      - search_next_results (distance+loop):  {sub.get('EXTENSION::search_next_results', 0)/total*100:.1f}%")
    print(f"      - search_priority_queue:                {sub.get('CORE::search_priority_queue', 0)/total*100:.1f}%")
    print(f"      - search_get_neighbors_logic:           {sub.get('EXTENSION::search_get_neighbors_logic', 0)/total*100:.1f}%")
    print(f"      - search_visited_set:                   {sub.get('CORE::search_visited_set', 0)/total*100:.1f}%")
    print(f"    INTEGRATION:  {integ_samples/total*100:5.1f}%  ({integ_samples:>15,} samples)")
    print(f"      - search_buffer_prefetch:               {sub.get('EXTENSION::search_buffer_prefetch', 0)/total*100:.1f}%")
    print(f"      - search_buffer_read_data:              {sub.get('EXTENSION::search_buffer_read_data', 0)/total*100:.1f}%")
    print(f"      - search_buffer_release:                {sub.get('EXTENSION::search_buffer_release', 0)/total*100:.1f}%")
    print(f"      - search_buffer_read_neighbors:         {sub.get('EXTENSION::search_buffer_read_neighbors', 0)/total*100:.1f}%")
    print(f"      - search_buffer_lwlock:                 {sub.get('EXTENSION::search_buffer_lwlock', 0)/total*100:.1f}%")
    print(f"      - FFI (sigsetjmp+thread_check):         {(sub.get('EXTENSION::search_ffi_sigsetjmp', 0)+sub.get('EXTENSION::search_ffi_thread_check', 0))/total*100:.1f}%")
    print(f"      - setup/teardown:                       {sum(sub.get(k,0) for k in integration_keys if 'setup' in k or 'teardown' in k)/total*100:.1f}%")
    print(f"    PG OVERHEAD:  {pg_samples/total*100:5.1f}%")
    print(f"    OTHER:        {other_samples/total*100:5.1f}%")
    if unclassified_ext > 0:
        print(f"    [unclassified EXTENSION: {unclassified_ext/total*100:.1f}%]")
    print()

# Cross-comparison: HNSW effective "algorithm" time vs DiskANN
print()
print("  HNSW vs DiskANN efficiency comparison at ~0.998 recall:")
print()

# HNSW ef=200
h = phase3["hnsw_m32_ef200"]["aggregate"]
h_bufs = h["total_shared_hit"]["mean"]
h_exec = h["exec_time_ms"]["mean"]
h_idx = h["index_time_ms"]["mean"]

# DiskANN r64 SV=200
d64 = phase3["diskann_r64_sv200"]["aggregate"]
d64_bufs = d64["total_shared_hit"]["mean"]
d64_exec = d64["exec_time_ms"]["mean"]
d64_idx = d64["index_time_ms"]["mean"]

# DiskANN at similar recall: r32 sv400
d32 = phase3["diskann_r32_sv400"]["aggregate"]
d32_bufs = d32["total_shared_hit"]["mean"]
d32_exec = d32["exec_time_ms"]["mean"]
d32_idx = d32["index_time_ms"]["mean"]

print(f"  {'Metric':<30} {'HNSW ef=200':>15} {'DA-r64 SV=200':>15} {'DA-r32 SV=400':>15}")
print(f"  {'-'*30} {'-'*15} {'-'*15} {'-'*15}")
print(f"  {'Recall':<30} {h['recall']:>15.4f} {d64['recall']:>15.4f} {d32['recall']:>15.4f}")
print(f"  {'Buffers/query':<30} {h_bufs:>15.0f} {d64_bufs:>15.0f} {d32_bufs:>15.0f}")
print(f"  {'Index scan ms':<30} {h_idx:>15.2f} {d64_idx:>15.2f} {d32_idx:>15.2f}")
print(f"  {'Buffers/ms':<30} {h_bufs/h_idx:>15.0f} {d64_bufs/d64_idx:>15.0f} {d32_bufs/d32_idx:>15.0f}")
print(f"  {'µs per buffer access':<30} {h_idx/h_bufs*1000:>15.2f} {d64_idx/d64_bufs*1000:>15.2f} {d32_idx/d32_bufs*1000:>15.2f}")
print()
print(f"  DiskANN r64 overhead per buffer vs HNSW: {(d64_idx/d64_bufs)/(h_idx/h_bufs):.2f}x slower per buf access")
print(f"  DiskANN r32 overhead per buffer vs HNSW: {(d32_idx/d32_bufs)/(h_idx/h_bufs):.2f}x slower per buf access")
print()

# Final: compute what fraction of DiskANN time is "pure integration overhead"
# If DiskANN processed buffers at HNSW speed, how fast would it be?
hnsw_us_per_buf = h_idx / h_bufs * 1000  # µs per buffer
da_at_hnsw_speed_r64 = d64_bufs * hnsw_us_per_buf / 1000  # ms
da_at_hnsw_speed_r32 = d32_bufs * hnsw_us_per_buf / 1000  # ms

print(f"  If DiskANN processed buffers at HNSW's efficiency:")
print(f"    r64 SV=200: {da_at_hnsw_speed_r64:.2f}ms instead of {d64_idx:.2f}ms (saves {d64_idx - da_at_hnsw_speed_r64:.2f}ms = {(d64_idx - da_at_hnsw_speed_r64)/d64_idx*100:.0f}%)")
print(f"    r32 SV=400: {da_at_hnsw_speed_r32:.2f}ms instead of {d32_idx:.2f}ms (saves {d32_idx - da_at_hnsw_speed_r32:.2f}ms = {(d32_idx - da_at_hnsw_speed_r32)/d32_idx*100:.0f}%)")
print()

print("=" * 80)
print("DONE")
print("=" * 80)
