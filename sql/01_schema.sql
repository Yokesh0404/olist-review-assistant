CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS review_docs (
  review_id        TEXT PRIMARY KEY,
  order_id         TEXT NOT NULL,
  review_score     SMALLINT NOT NULL,
  review_text      TEXT NOT NULL,
  customer_state   CHAR(2),
  product_category TEXT,
  is_late          BOOLEAN,
  review_date      DATE,
  embedding        vector(384)
);