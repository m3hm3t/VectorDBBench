#!/usr/bin/env python3
"""Check IDs in bench_vectors."""
import psycopg2
c = psycopg2.connect(host="/tmp", dbname="vectordb", user="postgres")
cur = c.cursor()
cur.execute("SELECT count(*), min(id), max(id) FROM bench_vectors")
print("count/min/max:", cur.fetchone())
cur.execute("SELECT id FROM bench_vectors ORDER BY id LIMIT 5")
print("first 5 ids:", [r[0] for r in cur.fetchall()])
cur.execute("SELECT id FROM bench_vectors ORDER BY id DESC LIMIT 5")
print("last 5 ids:", [r[0] for r in cur.fetchall()])
c.close()
