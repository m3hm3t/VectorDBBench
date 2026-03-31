#!/bin/bash
# =============================================================================
# PG Tuning + Benchmark for pg-diskann-vm-d32v6-3 (20.110.215.208)
# Replicates Round 3 config from 00_config_summary.md
# =============================================================================
set -euo pipefail

VM_HOST="azureuser@20.110.215.208"
SSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=no -i $HOME/.ssh/id_rsa_nopass $VM_HOST"
PG_BIN="/home/azureuser/.pgenv/pgsql/bin"
PGDATA="/home/azureuser/.pgenv/pgsql/data"

log() { echo "[$(date '+%H:%M:%S')] $*"; }

# ─── Phase 1: Configure Huge Pages ──────────────────────────────────────────
log "=== Phase 1: Configuring Huge Pages ==="
$SSH "
  echo 'Current hugepages:' && cat /proc/sys/vm/nr_hugepages
  echo 'Setting vm.nr_hugepages=18000 (36 GB for 32 GB shared_buffers + overhead) ...'
  sudo sysctl -w vm.nr_hugepages=18000
  echo 'Verifying ...'
  grep -i hugepages /proc/meminfo
  # Make persistent across reboot
  echo 'vm.nr_hugepages=18000' | sudo tee /etc/sysctl.d/99-hugepages.conf
  sudo sysctl -p /etc/sysctl.d/99-hugepages.conf 2>/dev/null || true
"

log "Huge pages configured."

# ─── Phase 2: Stop PG, apply tuning, restart ────────────────────────────────
log "=== Phase 2: Applying PG Tuning via ALTER SYSTEM ==="
$SSH "
  export PATH=$PG_BIN:\$PATH

  # Apply all settings via ALTER SYSTEM
  psql -U postgres -v ON_ERROR_STOP=1 <<'SQL'
-- Memory (sized for 128 GB RAM, D32s_v6)
ALTER SYSTEM SET shared_buffers = '32GB';
ALTER SYSTEM SET effective_cache_size = '96GB';
ALTER SYSTEM SET work_mem = '1GB';
ALTER SYSTEM SET maintenance_work_mem = '32GB';

-- Parallelism (32 vCPU)
ALTER SYSTEM SET max_worker_processes = 32;
ALTER SYSTEM SET max_parallel_workers = 32;
ALTER SYSTEM SET max_parallel_maintenance_workers = 28;
ALTER SYSTEM SET max_parallel_workers_per_gather = 4;

-- I/O (NVMe SSD)
ALTER SYSTEM SET effective_io_concurrency = 200;
ALTER SYSTEM SET random_page_cost = 1.1;

-- WAL (benchmark-only aggressive settings)
ALTER SYSTEM SET wal_level = 'minimal';
ALTER SYSTEM SET max_wal_senders = 0;
ALTER SYSTEM SET synchronous_commit = 'off';
ALTER SYSTEM SET full_page_writes = 'off';
ALTER SYSTEM SET max_wal_size = '4GB';
ALTER SYSTEM SET wal_buffers = '64MB';
ALTER SYSTEM SET checkpoint_timeout = 900;

-- Huge Pages
ALTER SYSTEM SET huge_pages = 'on';

-- Misc
ALTER SYSTEM SET jit = 'off';

-- Reset role-level overrides
ALTER ROLE postgres RESET maintenance_work_mem;
ALTER ROLE postgres RESET max_parallel_maintenance_workers;
ALTER ROLE postgres RESET max_parallel_workers;
SQL

  echo 'ALTER SYSTEM commands applied. Restarting PG ...'
  $PG_BIN/pg_ctl -D $PGDATA restart -w -t 60 2>&1
  
  echo 'Waiting for PG to accept connections ...'
  for i in \$(seq 1 30); do
    if $PG_BIN/pg_isready -q; then
      echo 'PG is ready.'
      break
    fi
    sleep 1
  done
"

# ─── Phase 3: Verify settings ───────────────────────────────────────────────
log "=== Phase 3: Verifying PG Settings ==="
$SSH "
  export PATH=$PG_BIN:\$PATH
  psql -U postgres -t -c \"
    SELECT name, setting, unit 
    FROM pg_settings 
    WHERE name IN (
      'shared_buffers','effective_cache_size','work_mem','maintenance_work_mem',
      'max_worker_processes','max_parallel_workers','max_parallel_maintenance_workers',
      'max_parallel_workers_per_gather','effective_io_concurrency','random_page_cost',
      'wal_level','max_wal_senders','synchronous_commit','full_page_writes',
      'max_wal_size','wal_buffers','checkpoint_timeout','huge_pages','jit'
    ) ORDER BY name;
  \"
"

log "=== PG Tuning Complete ==="
