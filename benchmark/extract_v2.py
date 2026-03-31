import json

with open('/root/VectorDBBench/benchmark/results_batch_release_v2/cohere_medium_1m/benchmark_results.json') as f:
    v2 = json.load(f)

for idx_name, idx_data in v2['indexes'].items():
    print(f'=== {idx_name} (build: {idx_data["build_time_s"]}s) ===')
    for sr in idx_data['search_results']:
        m = sr['median']
        print(f'  sv={sr["search_param_value"]}: QPS={m["qps"]}, recall={m["recall"]}, p50={m["p50_ms"]}, p99={m["p99_ms"]}')
    for cr in idx_data.get('concurrent_results', []):
        print(f'  concurrent keys: {list(cr.keys())}')
        m = cr.get('median', cr.get('summary', {}))
        print(f'  C={cr.get("concurrency","?")} sv={cr.get("search_param_value","?")}: {json.dumps(m, indent=2)[:200]}')
