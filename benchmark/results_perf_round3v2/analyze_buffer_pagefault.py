#!/usr/bin/env python3
"""Analyze buffer access patterns and page faults from folded perf stacks."""

def count_patterns(filepath):
    total = 0
    buffer_pin = 0
    buffer_lookup = 0
    lwlock = 0
    memcpy_libc = 0
    page_fault = 0
    brk_syscall = 0
    malloc_free = 0
    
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
            total += count
            
            funcs = stack.split(';')
            leaf = funcs[-1]
            
            if 'PinBuffer' in leaf or 'UnpinBuffer' in leaf:
                buffer_pin += count
            elif 'hash_search' in leaf:
                buffer_lookup += count
            elif 'LWLock' in leaf:
                lwlock += count
            elif leaf == '[libc.so.6]':
                memcpy_libc += count
            elif any(x in leaf for x in ['page_fault', 'exc_page_fault', 'handle_pte_fault', 
                                          'zap_pte_range', 'zap_pmd_range', 'unmap_page_range',
                                          'flush_tlb', 'hyperv_flush', 'do_anonymous_page',
                                          'alloc_anon_folio', 'unmap_single_vma']):
                page_fault += count
            elif leaf == 'brk':
                brk_syscall += count
            elif any(x in leaf for x in ['cfree', '__default_morecore']):
                malloc_free += count
    
    return {
        'total': total,
        'buffer_pin': buffer_pin,
        'buffer_lookup': buffer_lookup,
        'lwlock': lwlock,
        'memcpy_libc': memcpy_libc,
        'page_fault_kernel': page_fault,
        'brk_mmap': brk_syscall,
        'malloc_free': malloc_free,
    }


def count_buffer_access_sources(filepath):
    """Count WHERE buffer accesses come from: index traversal vs scan setup/teardown."""
    index_scan_buf = 0
    scan_end_buf = 0
    reorder_buf = 0
    other_buf = 0
    total_buf = 0
    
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
            
            # Check if this involves buffer operations
            is_buffer_op = any(x in f for f in funcs for x in 
                             ['PinBuffer', 'UnpinBuffer', 'ReadBuffer', 'ReleaseBuffer',
                              'hash_search_with_hash_value', 'LWLock', 'BufTable'])
            if not is_buffer_op:
                continue
            
            total_buf += count
            
            # Classify source
            has_gettuple = any('gettuple' in f for f in funcs)
            has_GetScanItems = any('GetScanItems' in f for f in funcs)
            has_endscan = any('endscan' in f for f in funcs)
            has_beginscan = any('beginscan' in f for f in funcs)
            has_cosine = any('cosine_distance' in f for f in funcs)
            has_rescan = any('rescan' in f for f in funcs)
            has_diskann_search = any('diskann' in f.lower() and ('search' in f.lower() or 'DiskANNIndex' in f) for f in funcs)
            
            if has_cosine:
                reorder_buf += count
            elif has_gettuple or has_GetScanItems or has_diskann_search:
                index_scan_buf += count
            elif has_endscan:
                scan_end_buf += count
            elif has_beginscan or has_rescan:
                scan_end_buf += count
            else:
                other_buf += count
    
    return {
        'total_buf_ops': total_buf,
        'index_traversal': index_scan_buf,
        'scan_setup_teardown': scan_end_buf,
        'reorder': reorder_buf,
        'other': other_buf,
    }


def analyze_per_neighbor_pages(filepath, index_type):
    """Estimate how many PG buffer pages are accessed per neighbor visited."""
    # For DiskANN: each neighbor requires reading (1) neighbor list page + (1) vector data page
    # For HNSW: each neighbor is on the same or adjacent page (neighbors + vectors co-located)
    
    # Count unique function patterns
    neighbor_read = 0
    vector_read = 0
    total = 0
    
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
            total += count
            
            funcs_str = stack
            if index_type == 'diskann':
                if 'PgNeighborAccessor' in funcs_str or 'read_neighbors' in funcs_str.lower():
                    neighbor_read += count
                elif 'PgDataPro' in funcs_str or 'read_data' in funcs_str.lower():
                    vector_read += count
            elif index_type == 'hnsw':
                if 'HnswLoadElement' in funcs_str:
                    vector_read += count
                if 'GetScanItems' in funcs_str:
                    neighbor_read += count
    
    return {
        'total': total,
        'neighbor_list_read': neighbor_read,
        'vector_data_read': vector_read,
    }


def main():
    configs = [
        ('hnsw_m32_ef200', 'hnsw'),
        ('diskann_r64_sv200', 'diskann'),
        ('diskann_r32_sv150', 'diskann'),
        ('diskann_r64_sv75', 'diskann'),
    ]
    
    # 1. Buffer & page fault breakdown
    print("=" * 80)
    print("  BUFFER OPERATIONS & PAGE FAULTS (leaf-function attribution)")
    print("=" * 80)
    print()
    
    header = f"{'':25s} {'HNSW m32_ef200':>16} {'DA r64_sv200':>16} {'DA r32_sv150':>16}"
    print(header)
    print("-" * 75)
    
    results = {}
    for cfg, itype in configs:
        results[cfg] = count_patterns(f'folded_cpuclock_{cfg}.txt')
    
    for metric in ['buffer_lookup', 'buffer_pin', 'lwlock', 'memcpy_libc', 'page_fault_kernel', 'brk_mmap', 'malloc_free']:
        vals = []
        for cfg in ['hnsw_m32_ef200', 'diskann_r64_sv200', 'diskann_r32_sv150']:
            r = results[cfg]
            pct = r[metric] / r['total'] * 100
            vals.append(f"{pct:>5.1f}%")
        print(f"  {metric:23s} {vals[0]:>16} {vals[1]:>16} {vals[2]:>16}")
    
    # 2. Buffer cost per hit 
    print()
    print("=" * 80)
    print("  BUFFER COST PER HIT (why each buffer access costs more in DiskANN)")
    print("=" * 80)
    print()
    
    # Key numbers
    data = [
        ("hnsw_m32_ef200", 200, 7067, 7.18, 0.998),
        ("diskann_r64_sv200", 200, 8603, 13.69, 0.999),
        ("diskann_r32_sv150", 150, 4037, 5.35, 0.992),
        ("diskann_r64_sv75", 75, 4055, 5.26, 0.995),
    ]
    
    print(f"  {'Config':25s} {'Candidates':>10} {'Buf Hits':>10} {'Buf/Cand':>10} {'us/Buf':>10} {'Latency':>10} {'Recall':>8}")
    print(f"  {'-'*25} {'-'*10} {'-'*10} {'-'*10} {'-'*10} {'-'*10} {'-'*8}")
    for name, cands, buf, lat, rec in data:
        buf_per = buf / cands
        us_per = (lat * 1000) / buf
        print(f"  {name:25s} {cands:>10} {buf:>10} {buf_per:>10.1f} {us_per:>9.2f} {lat:>9.2f}ms {rec:>7.4f}")
    
    # 3. Where buffer accesses originate
    print()
    print("=" * 80)
    print("  BUFFER ACCESS SOURCES (where in the call path)")
    print("=" * 80)
    print()
    
    for cfg, itype in [('hnsw_m32_ef200', 'hnsw'), ('diskann_r64_sv200', 'diskann'), ('diskann_r32_sv150', 'diskann')]:
        src = count_buffer_access_sources(f'folded_cpuclock_{cfg}.txt')
        total = src['total_buf_ops']
        print(f"  {cfg}:")
        for k in ['index_traversal', 'scan_setup_teardown', 'reorder', 'other']:
            v = src[k]
            pct = v / total * 100 if total > 0 else 0
            print(f"    {k:25s}: {v:>15,} ({pct:5.1f}%)")
        print()

    # 4. Structural explanation
    print("=" * 80)
    print("  ROOT CAUSE ANALYSIS")
    print("=" * 80)
    print()
    print("  DiskANN index storage layout:")
    print("    - Neighbor lists and vector data stored in SEPARATE page types")
    print("    - Each candidate visit requires:")
    print("      (a) Read neighbor list page -> get list of neighbor IDs")
    print("      (b) Read vector data page for EACH neighbor -> compute distance")
    print("    - With R=64, each node has up to 64 neighbors")
    print("    - Each vector = 768 dims * 4 bytes = 3072 bytes")
    print("    - ~2-3 vectors per 8KB page")
    print("    - Neighbors are scattered across many pages (poor locality)")
    print()
    print("  HNSW index storage layout:")
    print("    - Each index page stores: node metadata + neighbor list + vector")
    print("    - Visiting a neighbor often hits the SAME page (M=32, packed sequentially)")
    print("    - Neighbor lists are smaller (M=32 vs R=64)")
    print("    - Better page locality: sequential insert order -> nearby IDs on same pages")
    print()
    print("  Why DiskANN needs more buffer ops per candidate:")
    print("    1. Separate neighbor-list + vector-data pages = 2x page types to fetch")
    print("    2. Higher degree (R=64 vs M=32) = more neighbors to evaluate per hop")
    print("    3. Scattered vector storage = poor page reuse across neighbors")
    print("    4. Each PG buffer access goes through Rust FFI (pin/unpin/lwlock per page)")
    print()
    print("  Why each buffer op costs more (1.59us vs 1.02us):")
    print("    1. Rust->C FFI per buffer access: sigsetjmp + thread check (~1% CPU)")
    print("    2. Individual pin/unpin per page (no batching)")
    print("    3. Per-page LWLock acquire/release through FFI")
    print("    4. Memory allocation for SearchScratch per scan (causes page faults on teardown)")


if __name__ == '__main__':
    main()
