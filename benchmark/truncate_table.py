#!/usr/bin/env python3
"""Truncate bench_vectors and verify."""
import psycopg2
conn = psycopg2.connect(host="/tmp", dbname="vectordb", user="postgres")
conn.autocommit = True
cur = conn.cursor()
# Drop indexes
cur.execute("""
    SELECT indexname FROM pg_indexes
    WHERE tablename = 'bench_vectors' AND indexname NOT LIKE '%_pkey'
""")
for (name,) in cur.fetchall():
    print(f"DROP INDEX {name}")
    cur.execute(f"DROP INDEX IF EXISTS {name}")
# Truncate
cur.execute("TRUNCATE bench_vectors")
cur.execute("SELECT count(*) FROM bench_vectors")
print(f"Rows after truncate: {cur.fetchone()[0]}")
conn.close()
