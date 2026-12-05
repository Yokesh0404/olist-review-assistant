"""Step 5: copy vectors from data/embeddings.parquet into review_docs.embedding."""
import numpy as np
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from pgvector.psycopg2 import register_vector
from src.config import settings

emb = pd.read_parquet("data/embeddings.parquet")
print("Vectors in file:", len(emb))

# psycopg2 wants a plain postgresql:// address (SQLAlchemy needed the +psycopg2 part)
dsn = settings.DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://")
conn = psycopg2.connect(dsn)
register_vector(conn)  # teaches psycopg2 how to send numpy arrays as pgvector vectors

rows = [(rid, np.asarray(vec, dtype=np.float32))
        for rid, vec in zip(emb["review_id"], emb["embedding"])]

with conn, conn.cursor() as cur:
    execute_values(
        cur,
        """UPDATE review_docs AS r
           SET embedding = v.embedding
           FROM (VALUES %s) AS v(review_id, embedding)
           WHERE r.review_id = v.review_id""",
        rows, template="(%s, %s::vector)", page_size=1000)
    cur.execute("SELECT COUNT(*) FROM review_docs WHERE embedding IS NULL")
    print("Reviews still missing a vector:", cur.fetchone()[0])
conn.close()