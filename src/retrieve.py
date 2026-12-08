"""Step 6, 8, 9: filter with SQL, skip junk, rank by meaning, traced in Langfuse."""
import psycopg2
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer
from langfuse import observe
from src.config import settings

_model = None
_conn = None


def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBED_MODEL)
    return _model


def get_conn():
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg2.connect(
            settings.DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://")
        )
        _conn.autocommit = True
        register_vector(_conn)
        with _conn.cursor() as cur:
            cur.execute("SET hnsw.iterative_scan = relaxed_order")
    return _conn


@observe(name="retrieve")
def retrieve(question, state=None, category=None, ratings=None, late_only=False, k=5):
    q = get_model().encode("query: " + question, normalize_embeddings=True)

    where = ["embedding IS NOT NULL", "NOT is_junk"]
    params = {"q": q, "fetch": k * 4}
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
        LIMIT %(fetch)s
    """
    with get_conn().cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall()]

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
    for r in retrieve("Why are customers unhappy?", state="RJ",
                      category="bed_bath_table", ratings=[1]):
        print(r["similarity"], r["review_score"], r["review_text"][:80])