#!/bin/bash
# Setup script for benchmark VM
# Installs PostgreSQL 17, pgvector, pg_diskann, Python deps
set -euo pipefail

DATADRIVE="/datadrive"
PGDATA="$DATADRIVE/pgdata"
PGVERSION="17"

echo "=== Installing system dependencies ==="
sudo apt-get update -qq
sudo apt-get install -y -qq \
  build-essential git curl wget \
  libreadline-dev zlib1g-dev libssl-dev libxml2-dev \
  libpq-dev pkg-config cmake \
  python3-pip python3-venv \
  postgresql-common

echo "=== Installing PostgreSQL $PGVERSION from apt ==="
sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y
sudo apt-get install -y -qq postgresql-$PGVERSION postgresql-server-dev-$PGVERSION

echo "=== Building pgvector ==="
cd /tmp
if [ ! -d pgvector ]; then
  git clone --branch v0.8.1 https://github.com/pgvector/pgvector.git
fi
cd pgvector
make clean && make -j$(nproc) PG_CONFIG=/usr/lib/postgresql/$PGVERSION/bin/pg_config
sudo make install PG_CONFIG=/usr/lib/postgresql/$PGVERSION/bin/pg_config

echo "=== Building pg_diskann ==="
cd /tmp
if [ ! -d pg_diskann ]; then
  git clone --branch v0.6.3 https://github.com/microsoft/pg_diskann.git
fi
cd pg_diskann
make clean && make -j$(nproc) PG_CONFIG=/usr/lib/postgresql/$PGVERSION/bin/pg_config
sudo make install PG_CONFIG=/usr/lib/postgresql/$PGVERSION/bin/pg_config

echo "=== Setting up PostgreSQL data directory on $DATADRIVE ==="
sudo systemctl stop postgresql || true
sudo mkdir -p $PGDATA
sudo chown postgres:postgres $PGDATA
sudo chmod 700 $PGDATA

# Init cluster on datadrive
sudo -u postgres /usr/lib/postgresql/$PGVERSION/bin/initdb -D $PGDATA

# Configure postgresql.conf
sudo -u postgres tee $PGDATA/postgresql.conf > /dev/null << 'PGCONF'
# Connection
listen_addresses = '127.0.0.1'
port = 5432
max_connections = 200
unix_socket_directories = '/var/run/postgresql'

# Memory
shared_buffers = 32GB
effective_cache_size = 96GB
work_mem = 256MB
maintenance_work_mem = 8GB
wal_buffers = 256MB

# WAL
max_wal_size = 8GB
checkpoint_timeout = 900
checkpoint_completion_target = 0.9

# Parallelism
max_worker_processes = 32
max_parallel_workers = 28
max_parallel_maintenance_workers = 28
max_parallel_workers_per_gather = 4
effective_io_concurrency = 200

# Performance
random_page_cost = 1.1
huge_pages = try
jit = off

# Logging
log_directory = 'log'
logging_collector = on
log_filename = 'postgresql-%Y-%m-%d.log'

# Extensions
shared_preload_libraries = ''
PGCONF

# Trust local connections
sudo -u postgres tee $PGDATA/pg_hba.conf > /dev/null << 'HBA'
local   all   all                 trust
host    all   all   127.0.0.1/32  trust
host    all   all   ::1/128       trust
HBA

echo "=== Starting PostgreSQL ==="
sudo -u postgres /usr/lib/postgresql/$PGVERSION/bin/pg_ctl -D $PGDATA -l $PGDATA/log/server.log start
sleep 3

echo "=== Creating database and extensions ==="
sudo -u postgres psql -h /var/run/postgresql -c "CREATE DATABASE vectordb;" 2>/dev/null || true
sudo -u postgres psql -h /var/run/postgresql -d vectordb -c "CREATE EXTENSION IF NOT EXISTS vector;"
sudo -u postgres psql -h /var/run/postgresql -d vectordb -c "CREATE EXTENSION IF NOT EXISTS pg_diskann;"

echo "=== Installing Python dependencies ==="
cd /home/azureuser
python3 -m venv benchmark_venv
source benchmark_venv/bin/activate
pip install -q psycopg2-binary numpy matplotlib tqdm pyarrow requests

echo "=== Verify ==="
sudo -u postgres psql -h /var/run/postgresql -d vectordb -c "SELECT extname, extversion FROM pg_extension WHERE extname IN ('vector', 'pg_diskann') ORDER BY extname;"

echo "=== SETUP COMPLETE ==="
echo "PostgreSQL $PGVERSION running with data at $PGDATA"
echo "pgvector + pg_diskann installed"
echo "Python venv at /home/azureuser/benchmark_venv"
