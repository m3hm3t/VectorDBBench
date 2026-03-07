#!/bin/bash
export PATH=$HOME/.pgenv/pgsql-17.7/bin:$PATH
cd ~/VectorDBBench
source .venv/bin/activate

echo "=== Starting HNSW benchmark ==="
vectordbbench pgvectorhnsw \
  --host localhost \
  --port 5432 \
  --user-name postgres \
  --password bench123 \
  --db-name vectordb \
  --db-label pgvector-hnsw \
  --case-type Performance768D10M \
  --m 32 \
  --ef-construction 256 \
  --ef-search 256 \
  --maintenance-work-mem 8GB \
  --max-parallel-workers 28 \
  --k 10 \
  --num-concurrency 1,10,50,100

echo "=== HNSW done, starting DiskANN benchmark ==="
vectordbbench pgdiskann \
  --host localhost \
  --user-name postgres \
  --password bench123 \
  --db-name vectordb \
  --db-label pgdiskann \
  --case-type Performance768D10M \
  --max-neighbors 64 \
  --l-value-ib 100 \
  --l-value-is 100 \
  --maintenance-work-mem 8GB \
  --max-parallel-workers 28 \
  --k 10 \
  --num-concurrency 1,10,50,100

echo "=== All benchmarks complete ==="
