"""Copy review_docs (text + vectors) from local Docker Postgres to Supabase.
Uploads in small batches and resumes where it stopped if the connection drops."""
import io
import os
import time

import psycopg2
from dotenv import load_dotenv

load_dotenv(override=True)
TABLE = "review_docs"
BATCH = 1000


def connect(var):
    url = os.environ[var].replace("postgresql+psycopg2://", "postgresql://")
    conn = psycopg2.connect(url, connect_timeout=15, keepalives=1,
                            keepalives_idle=30, keepalives_interval=10, keepalives_count=5)
    conn.set_client_encoding("UTF8")
    return conn


src = connect("DATABASE_URL")            # local Docker
dst = connect("SUPABASE_DATABASE_URL")   # online
s, d = src.cursor(), dst.cursor()

# 1. Read the table design from the local DB
s.execute("""
    SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull
    FROM pg_attribute a
    WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped
    ORDER BY a.attnum""", (TABLE,))
cols = [f"{n} {t}{' NOT NULL' if nn else ''}" for n, t, nn in s.fetchall()]
s.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint "
          "WHERE conrelid = %s::regclass AND contype = 'p'", (TABLE,))
pk = s.fetchone()
if pk:
    cols.append(pk[0])
create_sql = f"CREATE TABLE IF NOT EXISTS {TABLE} (\n  " + ",\n  ".join(cols) + "\n)"
s.execute("SELECT indexname, indexdef FROM pg_indexes "
          "WHERE tablename = %s AND indexname NOT LIKE %s", (TABLE, "%_pkey"))
indexes = s.fetchall()
s.execute(f"SELECT count(*) FROM {TABLE}")
total = s.fetchone()[0]

# 2. Create the table online (keeps rows from an earlier run, so we can resume)
d.execute("CREATE EXTENSION IF NOT EXISTS vector")
d.execute(create_sql)
dst.commit()


def online_progress():
    d.execute(f"SELECT coalesce(max(review_id), ''), count(*) FROM {TABLE}")
    return d.fetchone()


last_id, done = online_progress()
print(f"Already online: {done}/{total} rows")

# 3. Copy in batches, ordered by review_id
start = time.time()
while True:
    q = s.mogrify(f"SELECT * FROM {TABLE} WHERE review_id > %s "
                  f"ORDER BY review_id LIMIT {BATCH}", (last_id,)).decode()
    buf = io.BytesIO()
    s.copy_expert(f"COPY ({q}) TO STDOUT", buf)
    if buf.tell() == 0:
        break                                    # nothing left to copy
    s.execute(f"SELECT max(review_id) FROM ({q}) x")
    batch_last = s.fetchone()[0]

    for attempt in range(1, 6):
        try:
            buf.seek(0)
            d.copy_expert(f"COPY {TABLE} FROM STDIN", buf)
            dst.commit()
            break
        except psycopg2.OperationalError as e:
            print(f"  connection dropped (try {attempt}/5), reconnecting...")
            try:
                dst.close()
            except Exception:
                pass
            time.sleep(5 * attempt)
            dst = connect("SUPABASE_DATABASE_URL")
            d = dst.cursor()
            if online_progress()[0] >= batch_last:   # the batch actually got saved
                break
    else:
        raise SystemExit("Upload keeps failing. Check your internet and run again (it resumes).")

    last_id = batch_last
    done = min(done + BATCH, total)
    print(f"{done}/{total} rows uploaded ({time.time() - start:.0f}s)")

# 4. Rebuild indexes AFTER loading (much faster than updating them row by row)
d.execute("SET statement_timeout = 0")
d.execute("SET maintenance_work_mem = '128MB'")
for name, ddl in indexes:
    t = time.time()
    print(f"Building index {name} ... (HNSW can take a few minutes)")
    d.execute(ddl.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    dst.commit()
    print(f"Index {name}: {time.time() - t:.0f}s")

# 5. Lock the table from the public web API, and refresh statistics
d.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
d.execute(f"ANALYZE {TABLE}")
dst.commit()

d.execute(f"SELECT count(*), count(*) FILTER (WHERE is_junk) FROM {TABLE}")
print("Supabase rows (total, junk):", d.fetchone())
src.close()
dst.close()