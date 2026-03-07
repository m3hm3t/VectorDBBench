#!/bin/bash
HNSW_PID=3841
echo "Waiting for HNSW benchmark (PID $HNSW_PID) to finish..."
while kill -0 $HNSW_PID 2>/dev/null; do
  sleep 60
  echo "$(date): HNSW still running..."
done
echo "$(date): HNSW finished. Starting DiskANN benchmark..."
export PATH=$HOME/.pgenv/pgsql-17.7/bin:$PATH
cd ~/VectorDBBench
source .venv/bin/activate
nohup vectordbbench pgdiskann \
  --host localhost \
  --port 5432 \
  --user-name postgres \
  --password bench123 \
  --db-name vectordb \
  --db-label pgdiskann \
  --case-type Performance768D10M \
  --max-neighbors 64 \
  --l-value-ib 100 \
  --l-value-is 100 \
  --maintenance-work-mem 64GB \
  --max-parallel-workers 28 \
  --k 10 \
  --num-concurrency 1,10,50,100 \
  > ~/diskann_benchmark.log 2>&1 &
echo "DiskANN started with PID $!"
