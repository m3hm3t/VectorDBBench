#!/usr/bin/env python3
"""Debug binary COPY encoding."""
import struct, io, numpy as np, psycopg2

# Test: encode known IDs and verify they come back correctly
ids = np.array([9004060, 4870944, 42, 9999994], dtype=np.int32)
print("Input IDs:", ids)
print("ids dtype:", ids.dtype)

# Method 1: convert to big-endian array then slice bytes
ids_be = ids.astype('>i4')
ids_bytes = ids_be.tobytes()
print(f"\nBig-endian array bytes (hex):")
for i in range(len(ids)):
    b = ids_bytes[i*4:(i+1)*4]
    print(f"  ids[{i}]={ids[i]:>10d}  bytes={b.hex()}  interpreted_as_BE={struct.unpack('>i', b)[0]}")

# Method 2: use struct.pack directly
print(f"\nstruct.pack verification:")
for v in ids:
    b = struct.pack('>i', int(v))
    print(f"  {v:>10d}  bytes={b.hex()}")

# Test binary COPY with these IDs
conn = psycopg2.connect(host="/tmp", dbname="vectordb", user="postgres")
conn.autocommit = True
cur = conn.cursor()

cur.execute("DROP TABLE IF EXISTS test_ids")
cur.execute("CREATE TABLE test_ids (id INTEGER PRIMARY KEY, embedding vector(4))")

# Build binary COPY buffer
buf = io.BytesIO()
buf.write(b"PGCOPY\n\xff\r\n\x00")
buf.write(struct.pack(">I", 0))
buf.write(struct.pack(">I", 0))

dim = 4
field_count = struct.pack('>h', 2)
id_len_bytes = struct.pack('>i', 4)
vec_data_len = 4 + dim * 4
vec_len_bytes = struct.pack('>i', vec_data_len)
vec_hdr = struct.pack('>HH', dim, 0)
vec = np.array([1.0, 2.0, 3.0, 4.0], dtype='>f4')

# Using bytearray method (same as streaming_load_data)
tuple_prefix = field_count + id_len_bytes
tuple_mid = vec_len_bytes + vec_hdr
vec_bytes = vec.tobytes()
vec_row_bytes = dim * 4

# Method A: from ids_bytes (slicing from big-endian array)
print("\n--- Method A: ids_be.tobytes() slicing ---")
for i in range(len(ids)):
    id_slice = ids_bytes[i*4:(i+1)*4]
    buf.write(field_count)
    buf.write(id_len_bytes)
    buf.write(id_slice)
    buf.write(vec_len_bytes)
    buf.write(vec_hdr)
    buf.write(vec_bytes)

buf.write(struct.pack('>h', -1))
buf.seek(0)

try:
    cur.copy_expert("COPY test_ids (id, embedding) FROM STDIN WITH (FORMAT binary)", buf)
    cur.execute("SELECT id FROM test_ids ORDER BY id")
    pg_ids = [r[0] for r in cur.fetchall()]
    print(f"Input:  {sorted(ids.tolist())}")
    print(f"PG out: {pg_ids}")
    match = sorted(ids.tolist()) == pg_ids
    print(f"Match: {match}")
except Exception as e:
    print(f"Error: {e}")

# Also check actual bench_vectors IDs
print("\n--- Checking bench_vectors ---")
cur.execute("SELECT id FROM bench_vectors ORDER BY id LIMIT 5")
print("First 5 IDs:", [r[0] for r in cur.fetchall()])
cur.execute("SELECT id FROM bench_vectors ORDER BY id DESC LIMIT 5")
print("Last 5 IDs:", [r[0] for r in cur.fetchall()])
cur.execute("SELECT min(id), max(id), count(*) FROM bench_vectors")
print("min/max/count:", cur.fetchone())

cur.execute("DROP TABLE IF EXISTS test_ids")
conn.close()
