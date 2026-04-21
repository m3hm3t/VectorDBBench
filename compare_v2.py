#!/usr/bin/env python3
import json

files = {
    'bl': 'benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json',
    'v1': 'benchmark/results_perf_opt_1/cohere_medium_1m/benchmark_results.json',
    'v2': 'benchmark/results_perf_opt_1_v2/cohere_medium_1m/benchmark_results.json',
}

data = {}
for name, path in files.items():
    with open(path) as f:
        data[name] = json.load(f)

def get_serial(d, idx, sv):
    for r in d['indexes'][idx]['search_results']:
        if r['search_param_value'] == sv:
            # Calculate median QPS from runs
            qps_list = sorted([run['qps'] for run in r['runs']])
            mid = len(qps_list) // 2
            return qps_list[mid] if len(qps_list) % 2 == 1 else (qps_list[mid-1] + qps_list[mid]) / 2
    return None

def get_conc(d, idx, sv, c):
    for r in d['indexes'][idx]['concurrent_results']:
        if r['search_param_value'] == sv:
            conc_data = r.get('concurrency', {})
            entry = conc_data.get(str(c))
            if entry:
                return entry['qps']
    return None

print('='*90)
print('perf_opt_1_v2 (prefetch=ON, batch_release=OFF) vs baseline_v2 and v1 (all ON)')
print('='*90)

for idx in ['diskann_r32', 'diskann_r64']:
    print(f'\n--- {idx} Serial ---')
    print(f'{"sv":>4}  {"Base_v2":>8}  {"v1(all)":>8}  {"v2(noBR)":>8}  {"v2/base":>8}  {"v2/v1":>8}')
    for sv in [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]:
        bq = get_serial(data['bl'], idx, sv)
        v1q = get_serial(data['v1'], idx, sv)
        v2q = get_serial(data['v2'], idx, sv)
        if bq and v1q and v2q:
            d_base = (v2q - bq) / bq * 100
            d_v1 = (v2q - v1q) / v1q * 100
            print(f'{sv:>4}  {bq:>8.1f}  {v1q:>8.1f}  {v2q:>8.1f}  {d_base:>+7.1f}%  {d_v1:>+7.1f}%')

    print(f'\n--- {idx} Concurrent (C=32) ---')
    print(f'{"sv":>4}  {"Base_v2":>8}  {"v1(all)":>8}  {"v2(noBR)":>8}  {"v2/base":>8}  {"v2/v1":>8}')
    for sv in [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]:
        bq = get_conc(data['bl'], idx, sv, 32)
        v1q = get_conc(data['v1'], idx, sv, 32)
        v2q = get_conc(data['v2'], idx, sv, 32)
        if bq and v1q and v2q:
            d_base = (v2q - bq) / bq * 100
            d_v1 = (v2q - v1q) / v1q * 100
            print(f'{sv:>4}  {bq:>8.0f}  {v1q:>8.0f}  {v2q:>8.0f}  {d_base:>+7.1f}%  {d_v1:>+7.1f}%')
