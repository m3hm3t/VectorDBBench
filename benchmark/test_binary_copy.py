#!/usr/bin/env python3
"""Test binary COPY format for pgvector."""
import struct, io, numpy as np, psycopg2

conn = psycopg2.connect(host="/tmp", dbname="vectordb", user="postgres")
conn.autocommit = True
cur = conn.cursor()

# Create a tiny test table
cur.execute("DROP TABLE IF EXISTS test_binary_copy")
cur.execute("CREATE TABLE test_binary_copy (id BIGINT, embedding vector(4))")

# Binary COPY format
buf = io.BytesIO()
# Header
buf.write(b"PGCOPY\n\xff\r\n\x00")
buf.write(struct.pack(">I", 0))  # flags
buf.write(struct.pack(">I", 0))  # ext length

# One tuple: id=42, embedding=[1.0, 2.0, 3.0, 4.0]
dim = 4
field_count = struct.pack(">h", 2)
id_len = struct.pack(">i", 8)
vec_data_len = 4 + dim * 4
vec_len = struct.pack(">i", vec_data_len)
vec_hdr = struct.pack(">HH", dim, 0)

buf.write(field_count)
buf.write(id_len)
buf.write(struct.pack(">q", 42))
buf.write(vec_len)
buf.write(vec_hdr)
vec = np.array([1.0, 2.0, 3.0, 4.0], dtype=">f4")
buf.write(vec.tobytes())

# Trailer
buf.write(struct.pack(">h", -1))

buf.seek(0)
print(f"Buffer size: {len(buf.getvalue())} bytes")
print(f"Buffer hex (first 50): {buf.getvalue()[:50].hex()}")

try:
    cur.copy_expert("COPY test_binary_copy (id, embedding) FROM STDIN WITH (FORMAT binary)", buf)
    print("COPY succeeded!")
    cur.execute("SELECT * FROM test_binary_copy")
    print(f"Result: {cur.fetchall()}")
except Exception as e:
    print(f"COPY failed: {e}")

cur.execute("DROP TABLE IF EXISTS test_binary_copy")
conn.close()
print("Done")
