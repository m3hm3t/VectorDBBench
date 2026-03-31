#!/usr/bin/env python3
"""
Deep investigation of search_next_results classification.
Check what stacks land in each subcategory — particularly the ambiguous ones.
"""
import json, os, re, sys

RESULTS = "/root/VectorDBBench/benchmark/results_perf_round3v2"
SCRIPT  = "/root/VectorDBBench/benchmark/perf_profile_round3.py"

# Import the categorize_stack function from the round3 script
sys.path.insert(0, "/root/VectorDBBench/benchmark")

# We can't easily import it (it has side effects), so let's replicate the check
# for a few key folded stacks.

def load_folded(fname):
    stacks = []
    with open(os.path.join(RESULTS, fname)) as f:
        for line in f:
            line = line.rstrip()
            if not line:
                continue
            parts = line.rsplit(" ", 1)
            if len(parts) == 2:
                try:
                    stacks.append((parts[0], int(parts[1])))
                except ValueError:
                    pass
    return stacks

print("=" * 80)
print("PART 1: What's ACTUALLY in search_next_results?")
print("=" * 80)
print()

# Check presence of key keywords in stacks for diskann_r32_sv150
stacks = load_folded("folded_cpuclock_diskann_r32_sv150.txt")
total = sum(c for _, c in stacks)

# Tally how many stacks have various keywords
has_search_internal = 0
has_next_results = 0
has_distance = 0
has_both_si_nr = 0
has_amgettuple = 0
has_si_and_distance = 0

for s, c in stacks:
    si = "search_internal" in s
    nr = "next_results" in s
    di = "distance" in s.lower()
    am = "amgettuple" in s
    
    if si: has_search_internal += c
    if nr: has_next_results += c
    if di: has_distance += c
    if am: has_amgettuple += c
    if si and nr: has_both_si_nr += c
    if si and di: has_si_and_distance += c

print(f"diskann_r32_sv150 (total: {total:,} samples):")
print(f"  has 'amgettuple':                 {has_amgettuple:>12,} ({has_amgettuple/total*100:.1f}%)")
print(f"  has 'search_internal':            {has_search_internal:>12,} ({has_search_internal/total*100:.1f}%)")
print(f"  has 'next_results':               {has_next_results:>12,} ({has_next_results/total*100:.1f}%)")
print(f"  has 'distance' (case-insensitive): {has_distance:>12,} ({has_distance/total*100:.1f}%)")
print(f"  has search_internal AND next_results: {has_both_si_nr:>12,} ({has_both_si_nr/total*100:.1f}%)")
print(f"  has search_internal AND distance:     {has_si_and_distance:>12,} ({has_si_and_distance/total*100:.1f}%)")
print()

# Show a few example stacks that would classify as search_next_results
# These are stacks with amgettuple + next_results but WITHOUT the earlier patterns
print("Example stacks that would classify as 'search_next_results':")
print("(amgettuple + next_results, but no buffer/FFI/PQ/hashbrown/search_internal/get_neighbors)")
print()

count = 0
nr_total_samples = 0
nr_stacks = []
for s, c in stacks:
    if "amgettuple" not in s:
        continue
    if "next_results" not in s:
        continue
    # Would earlier patterns catch this?
    if any(k in s for k in ["ReadBufferExtended", "StartReadBuffer", "PrefetchBuffer",
                            "UnlockReleaseBuffer", "LWLock", "check_active_thread",
                            "cee_scape", "start_paged_search", "from_datum",
                            "to_external_id", "get_neighbors", "hashbrown",
                            "reserve_rehash", "NeighborPriorityQueue"]):
        continue
    if "search_internal" in s:
        # This would be caught by CORE::search_distance_calc or search_internal_other
        continue
    # But also check: does "distance" appear AND "search_internal"?
    # No — we already skip search_internal above
    nr_total_samples += c
    nr_stacks.append((s, c))

nr_stacks.sort(key=lambda x: -x[1])
print(f"Total samples matching search_next_results criteria: {nr_total_samples:,} ({nr_total_samples/total*100:.1f}%)")
print(f"Number of distinct stack traces: {len(nr_stacks)}")
print()

for s, c in nr_stacks[:10]:
    # Show abbreviated stack (just the last few frames)
    frames = s.split(";")
    print(f"  [{c:,} samples] ...last 5 frames:")
    for f in frames[-5:]:
        # Truncate long Rust names
        if len(f) > 100:
            f = f[:97] + "..."
        print(f"    {f}")
    print()

print("=" * 80)
print("PART 2: What about search_internal stacks?")
print("=" * 80)
print()

# Check how many stacks with search_internal end up in CORE subcategories
si_no_earlier = 0
si_with_distance = 0
si_caught_earlier = 0
si_stacks_not_caught = []

for s, c in stacks:
    if "amgettuple" not in s or "search_internal" not in s:
        continue
    # Check if earlier patterns would catch it
    caught = False
    for k in ["ReadBufferExtended", "StartReadBuffer", "PrefetchBuffer",
              "UnlockReleaseBuffer", "LWLock", "check_active_thread",
              "cee_scape", "start_paged_search", "from_datum",
              "to_external_id", "RngSeedGenerator", "EnterRuntimeGuard",
              "SetCurrentGuard"]:
        if k in s:
            caught = True
            break
    
    if caught:
        si_caught_earlier += c
        continue
    
    # Check get_neighbors patterns
    if "get_neighbors" in s:
        if "grow_one" in s or "realloc" in s:
            si_caught_earlier += c  # neighbor_list_realloc
        else:
            si_caught_earlier += c  # get_neighbors_logic
        continue
    
    # Check hashbrown
    if "hashbrown" in s or "reserve_rehash" in s:
        si_caught_earlier += c  # visited_set
        continue
        
    # Check PQ
    if "NeighborPriorityQueue" in s:
        si_caught_earlier += c  # priority_queue
        continue
    
    # Not caught by earlier — would be search_distance_calc or search_internal_other
    si_no_earlier += c
    if "distance" in s.lower():
        si_with_distance += c
    si_stacks_not_caught.append((s, c))

si_stacks_not_caught.sort(key=lambda x: -x[1])
print(f"Stacks with search_internal in amgettuple:")
print(f"  Caught by earlier patterns (buffer/FFI/PQ/etc): {si_caught_earlier:,}")
print(f"  NOT caught by earlier (→ search_distance_calc or internal_other): {si_no_earlier:,} ({si_no_earlier/total*100:.1f}%)")
print(f"    of which has 'distance': {si_with_distance:,}")
print()

print("Example uncaught search_internal stacks:")
for s, c in si_stacks_not_caught[:10]:
    frames = s.split(";")
    print(f"  [{c:,} samples]")
    for f in frames[-5:]:
        if len(f) > 120:
            f = f[:117] + "..."
        print(f"    {f}")
    print()

print("=" * 80)
print("PART 3: Leaf-function based view (independent of stack classification)")
print("=" * 80)
print()

# Classify by LEAF FUNCTION (last frame) rather than stack
# This gives a function-level picture independent of the stack classification
from collections import defaultdict

leaf_algo = 0
leaf_integration = 0
leaf_pg = 0
leaf_other = 0
leaf_detail = defaultdict(int)

for s, c in stacks:
    frames = s.split(";")
    leaf = frames[-1] if frames else ""
    
    # Algorithm: core DiskANN logic
    if any(k in leaf for k in ["run_function_with_2", "distance", "Cosine",
                                "NeighborPriorityQueue", "insert",
                                "search_internal", "contains_simd",
                                "hash_one", "Hasher"]):
        leaf_algo += c
        leaf_detail[f"ALGO: {leaf[:80]}"] += c
    # Integration: PG buffer manager, FFI, pgrx
    elif any(k in leaf for k in ["ReadBuffer", "PrefetchBuffer", "UnlockRelease",
                                  "LWLock", "BufTable", "hash_search",
                                  "Pin", "Unpin", "check_active_thread",
                                  "sigsetjmp", "cee_scape", "PgBuffer",
                                  "get_buffer", "BufferProvider",
                                  "PgIndexStore", "get_neighbors",
                                  "PgNeighborAccessor",
                                  "start_paged_search", "palloc", "pfree",
                                  "emit_metrics", "ereport"]):
        leaf_integration += c
        leaf_detail[f"INT: {leaf[:80]}"] += c
    # PostgreSQL core
    elif any(k in leaf for k in ["parser", "planner", "ExecScan", "ExecLimit",
                                  "toast_fetch", "detoast", "printtup",
                                  "standard_planner", "pg_plan", "pg_parse",
                                  "base_yyparse", "MemoryContext"]):
        leaf_pg += c
        leaf_detail[f"PG: {leaf[:80]}"] += c
    # hashbrown (algorithm data structure)
    elif any(k in leaf for k in ["hashbrown", "reserve_rehash", "HashMap"]):
        leaf_algo += c
        leaf_detail[f"ALGO: {leaf[:80]}"] += c
    # libc (ambiguous — could be algorithm or integration depending on caller)
    elif any(k in leaf for k in ["memcpy", "memmove", "__memcmp", "malloc", "free",
                                  "cfree", "realloc"]):
        leaf_other += c
        leaf_detail[f"LIBC: {leaf[:80]}"] += c
    elif any(k in leaf for k in ["socket", "pq_", "send", "recv"]):
        leaf_other += c
        leaf_detail[f"NET: {leaf[:80]}"] += c
    else:
        leaf_other += c
        leaf_detail[f"???: {leaf[:80]}"] += c

print(f"diskann_r32_sv150 — Leaf-function classification:")
print(f"  ALGORITHM (distance, PQ, search_internal, hash):  {leaf_algo:>12,} ({leaf_algo/total*100:.1f}%)")
print(f"  INTEGRATION (PG buffers, FFI, pgrx, index store): {leaf_integration:>12,} ({leaf_integration/total*100:.1f}%)")
print(f"  PG OVERHEAD (parser, planner, executor, TOAST):   {leaf_pg:>12,} ({leaf_pg/total*100:.1f}%)")
print(f"  OTHER/LIBC:                                       {leaf_other:>12,} ({leaf_other/total*100:.1f}%)")
print()

# Show top leaf functions by category
print("Top ALGORITHM leaf functions:")
algo_funcs = [(k,v) for k,v in leaf_detail.items() if k.startswith("ALGO:")]
algo_funcs.sort(key=lambda x: -x[1])
for name, cnt in algo_funcs[:10]:
    print(f"  {cnt/total*100:5.1f}% ({cnt:>10,}) {name}")

print()
print("Top INTEGRATION leaf functions:")
int_funcs = [(k,v) for k,v in leaf_detail.items() if k.startswith("INT:")]
int_funcs.sort(key=lambda x: -x[1])
for name, cnt in int_funcs[:10]:
    print(f"  {cnt/total*100:5.1f}% ({cnt:>10,}) {name}")

print()
print("Top PG leaf functions:")
pg_funcs = [(k,v) for k,v in leaf_detail.items() if k.startswith("PG:")]
pg_funcs.sort(key=lambda x: -x[1])
for name, cnt in pg_funcs[:10]:
    print(f"  {cnt/total*100:5.1f}% ({cnt:>10,}) {name}")

print()
print("Top OTHER/LIBC leaf functions:")
oth_funcs = [(k,v) for k,v in leaf_detail.items() if k.startswith(("LIBC:", "NET:", "???:"))]
oth_funcs.sort(key=lambda x: -x[1])
for name, cnt in oth_funcs[:10]:
    print(f"  {cnt/total*100:5.1f}% ({cnt:>10,}) {name}")

print()
print("=" * 80)
print("PART 4: Same leaf analysis for HNSW ef=200")
print("=" * 80)
print()

hnsw_stacks = load_folded("folded_cpuclock_hnsw_m32_ef200.txt")
hnsw_total = sum(c for _, c in hnsw_stacks)

h_algo = 0
h_integration = 0
h_pg = 0
h_other = 0
h_detail = defaultdict(int)

for s, c in hnsw_stacks:
    frames = s.split(";")
    leaf = frames[-1] if frames else ""
    
    # HNSW algorithm in pgvector (C code, all in postgres DSO)
    if any(k in leaf for k in ["hnsw", "pairingheap", "visited",
                                "GetCandidate", "GetBest"]):
        h_algo += c
        h_detail[f"ALGO: {leaf[:80]}"] += c
    elif any(k in leaf for k in ["ReadBuffer", "PrefetchBuffer", "UnlockRelease",
                                  "LWLock", "BufTable", "hash_search",
                                  "Pin", "Unpin"]):
        h_integration += c
        h_detail[f"INT: {leaf[:80]}"] += c
    elif any(k in leaf for k in ["distance", "cosine", "inner_product", "l2"]):
        h_algo += c
        h_detail[f"ALGO: {leaf[:80]}"] += c
    elif any(k in leaf for k in ["parser", "planner", "ExecScan", "ExecLimit",
                                  "toast_fetch", "detoast", "printtup",
                                  "standard_planner", "pg_plan", "pg_parse",
                                  "MemoryContext"]):
        h_pg += c
        h_detail[f"PG: {leaf[:80]}"] += c
    elif any(k in leaf for k in ["socket", "pq_", "send", "recv"]):
        h_other += c
        h_detail[f"NET: {leaf[:80]}"] += c
    elif any(k in leaf for k in ["memcpy", "memmove", "malloc", "free", "realloc"]):
        h_other += c
        h_detail[f"LIBC: {leaf[:80]}"] += c
    else:
        h_other += c
        h_detail[f"???: {leaf[:80]}"] += c

print(f"hnsw_m32_ef200 — Leaf-function classification:")
print(f"  ALGORITHM:    {h_algo:>12,} ({h_algo/hnsw_total*100:.1f}%)")
print(f"  INTEGRATION:  {h_integration:>12,} ({h_integration/hnsw_total*100:.1f}%)")
print(f"  PG OVERHEAD:  {h_pg:>12,} ({h_pg/hnsw_total*100:.1f}%)")
print(f"  OTHER/LIBC:   {h_other:>12,} ({h_other/hnsw_total*100:.1f}%)")
print()

print("Top HNSW leaf functions (all categories):")
all_h = sorted(h_detail.items(), key=lambda x: -x[1])
for name, cnt in all_h[:20]:
    print(f"  {cnt/hnsw_total*100:5.1f}% ({cnt:>10,}) {name}")

print()
print("=" * 80)
print("PART 5: Cross-check — Phase 5 function self-time vs Phase 2 subcategories")
print("=" * 80)
print()

with open(f"{RESULTS}/phase5_extension_hotspots.json") as f:
    phase5 = json.load(f)

for cfg in ["diskann_r32_sv150", "diskann_r32_sv400"]:
    p5 = phase5[cfg]
    print(f"{cfg} — Top functions from Phase 5 (self time, % of total):")
    algo_self = 0
    integ_self = 0
    for fn in p5["top_functions"]:
        pct = fn["percent"]
        name = fn["simplified"]
        # Classify
        if any(k in name for k in ["run_function_with_2", "NeighborPriorityQueue",
                                     "search_internal", "contains_simd",
                                     "hash_one", "HashMap", "hashbrown",
                                     "Hasher", "reserve_rehash"]):
            tag = "ALGO"
            algo_self += pct
        elif any(k in name for k in ["PgIndexStore", "PgBuffer", "BufferProvider",
                                      "PgNeighborAccessor", "check_active_thread",
                                      "call_with_sigsetjmp", "call_from_c_to_rust",
                                      "__tls_get_addr", "RawVecInner", "RawVec",
                                      "FullAccessor", "finish_grow",
                                      "do_reserve_and_handle", "__rust"]):
            tag = "INT "
            integ_self += pct
        else:
            tag = "??? "
        print(f"    {pct:5.2f}% [{tag}] {name}")
    
    print(f"\n  TOTAL self-time in pg_diskann.so — ALGO: {algo_self:.1f}%  INT: {integ_self:.1f}%")
    print(f"  DSO breakdown: pg_diskann.so = {p5['dso_breakdown'][1]['percent']}% of total")
    print()

print("=" * 80)
print("DONE")
print("=" * 80)
