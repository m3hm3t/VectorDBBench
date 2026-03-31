#!/usr/bin/env python3
"""
Analyze perf folded stacks to separate:
  - Core algorithm (DiskANN core lib / HNSW graph traversal + distance compute)
  - Extension wrapper (pg_diskann pgrx/FFI layer / pgvector's C setup/teardown)
  - PG overhead (parser, planner, executor framework)
  - Reorder/TOAST (cosine_distance reranking + heap fetch)
  - Other (network, uncategorized)
"""
import sys
import os

def classify_hnsw(stack, funcs):
    """Classify HNSW stack into categories."""
    has_cosine = any('cosine_distance' in f for f in funcs)
    has_toast = any('toast' in f.lower() or 'detoast' in f.lower() for f in funcs)
    has_GetScanItems = any('GetScanItems' in f for f in funcs)
    has_hnswgettuple = any('hnswgettuple' in f for f in funcs)
    has_hnswendscan = any('hnswendscan' in f for f in funcs)
    has_hnswbeginscan = any('hnswbeginscan' in f for f in funcs)
    has_hnswrescan = any('hnswrescan' in f for f in funcs)
    has_parser = any(f in ('pg_parse_query', 'raw_parser', 'parse_analyze_fixedparams') or 'yyparse' in f for f in funcs)
    has_planner = any(f in ('pg_plan_query', 'standard_planner') or f == 'planner' for f in funcs)
    has_portal_drop = any('PortalDrop' in f for f in funcs)
    has_hnsw_any = any('hnsw' in f.lower() for f in funcs)
    
    # Reorder/TOAST (cosine_distance called from executor for reranking)
    if has_cosine:
        return 'reorder_toast'
    
    # HNSW core algorithm: inside hnswgettuple -> GetScanItems (graph walk + distance)
    if has_GetScanItems or has_hnswgettuple:
        return 'core_algorithm'
    
    # pgvector extension wrapper: beginscan, endscan, rescan setup/teardown
    if has_hnswendscan or has_hnswbeginscan or has_hnswrescan:
        return 'extension_wrapper'
    
    # PG overhead
    if has_parser or has_planner:
        return 'pg_overhead'
    if has_portal_drop and not has_hnsw_any:
        return 'pg_overhead'
    if 'exec_simple_query' in stack and 'PortalRun' not in stack:
        return 'pg_overhead'
    if 'PostgresMain' in stack and 'exec_simple_query' not in stack:
        return 'pg_overhead'
    
    # Network/other
    if 'ReadyForQuery' in stack or 'pq_' in stack:
        return 'other'
    
    return 'other'


def classify_diskann(stack, funcs):
    """Classify DiskANN stack, separating core library from pg_diskann extension."""
    has_cosine = any('cosine_distance' in f for f in funcs)
    has_toast = any('toast' in f.lower() or 'detoast' in f.lower() for f in funcs)
    
    # Check for DiskANN core library functions (the actual algorithm)
    # These are from diskann crate / diskann_wide / diskann_vector
    is_diskann_core = any(
        'diskann::graph::index::DiskANNIndex' in f or
        'diskann_wide::' in f or
        'diskann_vector::' in f or
        'NeighborPriorityQueue' in f or
        'hashbrown::' in f or  # visited set
        'core::hash::sip' in f or  # hash for visited set
        'ContainsSimd' in f
        for f in funcs
    )
    
    # Check for pg_diskann extension-specific functions (wrapper/FFI)
    is_pg_diskann_ext = any(
        'pg_diskann::storage' in f or
        'pg_diskann::pgrx' in f or
        'pgrx_pg_sys::' in f or
        'pgrx::rel::' in f or
        'cee_scape::' in f or
        'call_with_sigsetjmp' in f or
        'pg_guard_ffi' in f or
        '__tls_get_addr' in f or
        'check_active_thread' in f
        for f in funcs
    )
    
    # Check for PG buffer manager (called from pg_diskann for page access)
    is_pg_buffer = any(
        'ReadBufferExtended' in f or
        'ReleaseBuffer' in f or
        'LWLock' in f or
        'PinBuffer' in f or
        'UnpinBuffer' in f or
        'BufTableLookup' in f
        for f in funcs
    )
    
    has_parser = any(f in ('pg_parse_query', 'raw_parser', 'parse_analyze_fixedparams') or 'yyparse' in f for f in funcs)
    has_planner = any(f in ('pg_plan_query', 'standard_planner') or f == 'planner' for f in funcs)
    has_portal_drop = any('PortalDrop' in f for f in funcs)
    has_diskann_any = any('diskann' in f.lower() for f in funcs)
    
    # Reorder/TOAST
    if has_cosine:
        return 'reorder_toast'
    
    # PG overhead
    if has_parser or has_planner:
        return 'pg_overhead'
    if has_portal_drop and not has_diskann_any:
        return 'pg_overhead'
    if 'exec_simple_query' in stack and 'PortalRun' not in stack:
        return 'pg_overhead'
    if 'PostgresMain' in stack and 'exec_simple_query' not in stack:
        return 'pg_overhead'
    
    # Separate core algorithm from extension wrapper
    # Priority: if the leaf function or deepest function is in core lib, it's core
    if is_diskann_core and not is_pg_diskann_ext:
        return 'core_algorithm'
    if is_pg_diskann_ext and not is_diskann_core:
        return 'extension_wrapper'
    if is_diskann_core and is_pg_diskann_ext:
        # Mixed - check what the leaf (self-time) function is
        leaf = funcs[-1]
        if any(x in leaf for x in ['diskann::', 'diskann_wide::', 'diskann_vector::', 
                                     'NeighborPriorityQueue', 'hashbrown::', 'core::hash',
                                     'ContainsSimd']):
            return 'core_algorithm'
        else:
            return 'extension_wrapper'
    
    # PG buffer manager used from extension for page fetch  
    if is_pg_buffer and has_diskann_any:
        return 'extension_wrapper'
    
    if 'ReadyForQuery' in stack or 'pq_' in stack:
        return 'other'
    
    return 'other'


def analyze_file(filepath, classifier, label):
    categories = {}
    detailed = {}
    
    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.rsplit(' ', 1)
            if len(parts) != 2:
                continue
            stack, count_str = parts
            try:
                count = int(count_str)
            except ValueError:
                continue
            
            funcs = stack.split(';')
            cat = classifier(stack, funcs)
            categories[cat] = categories.get(cat, 0) + count
            
            leaf = funcs[-1] if funcs else 'unknown'
            key = (cat, leaf)
            detailed[key] = detailed.get(key, 0) + count
    
    total = sum(categories.values())
    
    print(f"\n{'='*70}")
    print(f"  {label}")
    print(f"  Total samples: {total:,}")
    print(f"{'='*70}")
    print()
    print(f"  {'Category':<25} {'Samples':>15} {'%':>7}")
    print(f"  {'-'*25} {'-'*15} {'-'*7}")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        pct = count / total * 100 if total > 0 else 0
        print(f"  {cat:<25} {count:>15,} {pct:>6.1f}%")
    
    print()
    for cat in ['core_algorithm', 'extension_wrapper', 'reorder_toast', 'pg_overhead', 'other']:
        if cat not in categories:
            continue
        cat_total = categories[cat]
        cat_pct = cat_total / total * 100 if total > 0 else 0
        print(f"  --- {cat} ({cat_pct:.1f}%) ---")
        cat_items = [(k, v) for k, v in detailed.items() if k[0] == cat]
        cat_items.sort(key=lambda x: -x[1])
        for (c, func), count in cat_items[:8]:
            pct = count / total * 100
            print(f"    {pct:>5.1f}%  {count:>12,}  {func[:70]}")
        print()
    
    return categories, total


def main():
    base = '/root/VectorDBBench/benchmark/results_perf_round3v2'
    
    configs = [
        ('folded_cpuclock_hnsw_m32_ef200.txt', classify_hnsw, 
         'pgvector HNSW m32 ef200 (QPS=127, 7.18ms, recall=0.998)'),
        ('folded_cpuclock_diskann_r64_sv200.txt', classify_diskann,
         'pg_diskann R64 SV200 (QPS=69, 14.13ms, recall=0.999)'),
        ('folded_cpuclock_diskann_r32_sv150.txt', classify_diskann,
         'pg_diskann R32 SV150 (QPS=169, 5.52ms, recall=0.992)'),
        ('folded_cpuclock_diskann_r64_sv75.txt', classify_diskann,
         'pg_diskann R64 SV75 (QPS=168, 5.57ms, recall=0.995)'),
    ]
    
    results = {}
    for fname, classifier, label in configs:
        fpath = os.path.join(base, fname)
        if os.path.exists(fpath):
            cats, total = analyze_file(fpath, classifier, label)
            results[label] = (cats, total)
    
    # Summary comparison table
    print(f"\n{'='*70}")
    print("  SUMMARY: Core Algorithm vs Extension Wrapper")
    print(f"{'='*70}")
    print()
    print(f"  {'Config':<35} {'Core Algo':>10} {'Ext Wrap':>10} {'Reorder':>10} {'PG':>10} {'Other':>10}")
    print(f"  {'-'*35} {'-'*10} {'-'*10} {'-'*10} {'-'*10} {'-'*10}")
    
    for label, (cats, total) in results.items():
        short = label.split('(')[0].strip()
        core = cats.get('core_algorithm', 0) / total * 100
        ext = cats.get('extension_wrapper', 0) / total * 100
        reorder = cats.get('reorder_toast', 0) / total * 100
        pg = cats.get('pg_overhead', 0) / total * 100
        other = cats.get('other', 0) / total * 100
        print(f"  {short:<35} {core:>9.1f}% {ext:>9.1f}% {reorder:>9.1f}% {pg:>9.1f}% {other:>9.1f}%")


if __name__ == '__main__':
    main()
