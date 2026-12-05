"""Step 6: filter with SQL, then rank by meaning."""
import psycopg2
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer
from src.config import settings

_model = None
_conn = None

def get_model():
    """Load the embedding model once, then reuse it (loading takes seconds)."""
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBED_MODEL)
    return _model

def get_conn():
    """Open one database connection and reuse it."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg2.connect(settings.DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://"))
        _conn.autocommit = True
        register_vector(_conn)
        with _conn.cursor() as cur:
            # with strict filters, keep searching the index until enough matching rows are found
            cur.execute("SET hnsw.iterative_scan = relaxed_order")
    return _conn

def retrieve(question, state=None, category=None, ratings=None, late_only=False, k=5):
    q = get_model().encode("query: " + question, normalize_embeddings=True)

    # build the WHERE clause only from filters that are set
    where = ["embedding IS NOT NULL"]
    params = {"q": q, "fetch": k * 4}   # fetch extra, duplicates get dropped below
    if state:
        where.append("customer_state = %(state)s")
        params["state"] = state
    if category:
        where.append("product_category = %(category)s")
        params["category"] = category
    if ratings:
        where.append("review_score = ANY(%(ratings)s)")
        params["ratings"] = list(ratings)
    if late_only:
        where.append("is_late")

    sql = f"""
        SELECT review_id, review_text, review_score, customer_state,
               product_category, is_late,
               round((1 - (embedding <=> %(q)s))::numeric, 3) AS similarity
        FROM review_docs
        WHERE {' AND '.join(where)}
        ORDER BY embedding <=> %(q)s
        LIMIT %(fetch)s"""

    with get_conn().cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall()]

    # keep only the first copy of each text, so the LLM sees k different reviews
    seen, unique = set(), []
    for r in rows:
        key = r["review_text"].lower().strip(" .!")
        if key not in seen:
            seen.add(key)
            unique.append(r)
        if len(unique) == k:
            break
    return unique

if __name__ == "__main__":
    results = retrieve("why are customers unhappy?",
                       state="RJ", category="bed_bath_table", ratings=[1])
    for r in results:
        print(r["similarity"], r["review_score"], r["customer_state"],
              r["product_category"], r["is_late"], "|", r["review_text"])