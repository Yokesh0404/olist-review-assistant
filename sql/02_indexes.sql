-- HNSW: a graph index that jumps quickly to the nearest vectors (approximate, very fast)
CREATE INDEX IF NOT EXISTS review_docs_embedding_hnsw
  ON review_docs USING hnsw (embedding vector_cosine_ops);

-- A normal index for the 4 SQL filters
CREATE INDEX IF NOT EXISTS review_docs_filters
  ON review_docs (customer_state, product_category, review_score, is_late);

-- Refresh PostgreSQL's statistics so it picks the best plan
ANALYZE review_docs;