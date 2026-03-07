#!/usr/bin/env python3
"""Debug recall: run actual PG search and compare with GT."""
import pandas as pd
import numpy as np
import psycopg2
import sys

# Load GT
gt = pd.read_parquet("data/cohere_large_10m/neighbors.parquet")
gt_neighbors = np.array(gt["neighbors_id"].tolist(), dtype=np.int64)
print(f"GT: {gt_neighbors.shape} (queries × neighbors)")
print(f"GT first query, top-10: {gt_neighbors[0, :10]}")

# Load test vectors
test = pd.read_parquet("data/cohere_large_10m/test.parquet", columns=["emb"])
test_vecs = np.array(test["emb"].tolist(), dtype=np.float32)
print(f"Test: {test_vecs.shape}")

# Connect to PG
conn = psycopg2.connect(host="/tmp", dbname="vectordb", user="postgres")
cur = conn.cursor()

# Check table
cur.execute("SELECT count(*) FROM bench_vectors")
print(f"PG rows: {cur.fetchone()[0]:,}")

# Check if GT IDs exist in PG
gt_ids_sample = gt_neighbors[0, :10].tolist()
cur.execute("SELECT id FROM bench_vectors WHERE id = ANY(%s)", (gt_ids_sample,))
found = [r[0] for r in cur.fetchall()]
print(f"\nGT top-10 IDs: {gt_ids_sample}")
print(f"Found in PG:   {found}")
print(f"Match: {len(found)}/{len(gt_ids_sample)}")

# Run actual search for first query
qvec = test_vecs[0]
vec_str = '[' + ','.join(f'{x:.8g}' for x in qvec) + ']'

# Set search params
cur.execute("SET hnsw.ef_search = 200")
cur.execute(f"""
    SELECT id FROM bench_vectors
    ORDER BY embedding <=> '{vec_str}'::vector
    LIMIT 10
""")
pg_results = [r[0] for r in cur.fetchall()]
print(f"\nPG search results (hnsw ef=200): {pg_results}")
print(f"GT top-10:                        {gt_neighbors[0, :10].tolist()}")

# Compute recall
gt_set = set(gt_neighbors[0, :10].tolist())
recall = sum(1 for r in pg_results if r in gt_set) / len(gt_set)
print(f"Recall@10: {recall:.4f}")

# Check if there's an index
cur.execute("""
    SELECT indexname, indexdef FROM pg_indexes
    WHERE tablename = 'bench_vectors' AND indexname NOT LIKE '%_pkey'
""")
for name, defn in cur.fetchall():
    print(f"\nIndex: {name}")
    print(f"  {defn}")

conn.close()
