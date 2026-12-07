-- Step 8: flag reviews with no real content so retrieval skips them
ALTER TABLE review_docs ADD COLUMN IF NOT EXISTS is_junk BOOLEAN NOT NULL DEFAULT false;

UPDATE review_docs
SET is_junk = (
    review_text !~ '[[:alpha:]]{3}'
    OR (review_text !~ '\s' AND review_text ~ '([[:alpha:]])\1{4,}')
);

SELECT is_junk, count(*) FROM review_docs GROUP BY is_junk;