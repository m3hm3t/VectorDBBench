import json

files = {
    'hnsw_baseline': 'benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json',
    'hnsw_vm1': 'benchmark/results_hnsw_vm1/cohere_medium_1m/benchmark_results.json',
    'da_baseline': 'benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json',
    'perf_opt_2': 'benchmark/results_perf_opt_2/cohere_medium_1m/benchmark_results.json',
    'perf_opt_3': 'benchmark/results_perf_opt_3/cohere_medium_1m/benchmark_results.json',
}

for name, path in files.items():
    try:
        with open(path) as f:
            d = json.load(f)
        meta = d.get('metadata', {})
        print(f'=== {name} ===')
        print(f'  VM: {meta.get("vm_name", "?")}, host: {meta.get("hostname", "?")}')
        print(f'  Indexes: {list(d["indexes"].keys())}')
        for idx_name, idx in d['indexes'].items():
            bt = idx.get("build_time_s", 0)
            sz = idx.get("index_size_mb", 0)
            print(f'  {idx_name}: build={bt:.1f}s, size={sz:.0f}MB')
            sr = idx.get('search_results', [])
            cr = idx.get('concurrent_results', [])
            print(f'    serial points: {len(sr)}, concurrent points: {len(cr)}')
            if sr:
                first_m = sr[0]['median']
                last_m = sr[-1]['median']
                print(f'    recall range: {first_m["recall"]:.4f} - {last_m["recall"]:.4f}')
                print(f'    QPS range: {last_m["qps"]:.0f} - {first_m["qps"]:.0f}')
                # Print all serial points
                for s in sr:
                    m = s['median']
                    print(f'      param={s["search_param_value"]:>3} R={m["recall"]:.4f} QPS={m["qps"]:.1f} P99={m["p99_ms"]:.2f}')
        print()
    except Exception as e:
        print(f'=== {name} === ERROR: {e}')
        print()
