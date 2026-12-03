# LEARNINGS

## Step 0 to 2: setup and data
- Built: project folder, PostgreSQL + pgvector in Docker, review_docs table with 42,028 reviews.
- Broke: "No module named psycopg". Fixed by writing postgresql+psycopg2:// in the database URL.

## Step 3: what the reviews look like
- Median review is 54 characters (max 229), so one review = one chunk, no splitting.
- Unhappy customers write more: 1-star is about 21% of reviews with text.
- Late delivery: average rating 2.15 vs 4.00 on time; never delivered 1.52.
- The late flag missed real delivery complaints, so SQL filters alone are not enough.
- Keyword search misses wordings ("atraso" only 379 times; "recomendo" also matches "não recomendo"), so we need embeddings.

## Test questions (for Step 10)
1. Why do customers in RJ give 1-star reviews for bed_bath_table?
2. What do customers complain about when a delivery is late?
3. What do 5-star reviewers in SP praise most?