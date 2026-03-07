#!/bin/bash
set -e

cd ~/VectorDBBench
source .venv/bin/activate
export PATH=$HOME/.pgenv/pgsql-17.7/bin:$PATH

echo "=== Starting HNSW benchmark (Cohere 768D 1M) ==="
vectordbbench pgvectorhnsw \
  --host localhost \
  --port 5432 \
  --user-name postgres \
  --password bench123 \
  --db-name vectordb \
  --db-label pgvector-hnsw-1m \
  --case-type Performance768D1M \
  --m 32 \
  --ef-construction 256 \
  --ef-search 256 \
  --maintenance-work-mem 8GB \
  --max-parallel-workers 28 \
  --k 10 \
  --num-concurrency 1,10,50,100

echo "=== HNSW benchmark finished ==="

echo "=== Starting DiskANN benchmark (Cohere 768D 1M) ==="
vectordbbench pgdiskann \
  --host localhost \
  --user-name postgres \
  --password bench123 \
  --db-name vectordb \
  --db-label pgdiskann-1m \
  --case-type Performance768D1M \
  --max-neighbors 32 \
  --l-value-ib 100 \
  --l-value-is 100 \
  --maintenance-work-mem 8GB \
  --max-parallel-workers 28 \
  --k 10 \
  --num-concurrency 1,10,50,100

echo "=== DiskANN benchmark finished ==="
echo "=== All benchmarks complete ==="
