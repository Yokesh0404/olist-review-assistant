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

## Step 4 and 5: embeddings and search
- Embedded 42,028 reviews with multilingual-e5-small in 24.9 minutes (CPU). Saved to data/embeddings.parquet.
- "the product arrived broken" (English) found Portuguese "produto chegou quebrado" reviews. 3 of 5 exact, 2 near misses.
- Search: 858 ms with Seq Scan (no index, cold) went down to 0.83 ms with HNSW index.
- HNSW is approximate: very fast, may rarely miss a neighbour.
- Notebook trap: restart the kernel after editing a .py file (Python caches imports).

## Step 6: filtered retrieval
- SQL filters first (state, category, rating, late), then rank by meaning. All results obey the filters.
- Values passed as parameters (%(state)s), never pasted into SQL, to prevent SQL injection.
- hnsw.iterative_scan keeps searching when strict filters remove most nearest neighbours.
- Problem found: 4 of 5 results were the same text "Muita demora na entrega". Fix: fetch k*4, drop duplicate texts, keep 5 different ones.
- Small groups give lower similarity (SP + drinks: 0.75 to 0.77 vs 0.80+), a sign of thin evidence.

## Step 7: generation (the G in RAG)
- Groq model llama-3.3-70b-versatile was retired (404 model_not_found). Listed models with client.models.list() and switched to openai/gpt-oss-120b.
- 401 = bad key, 404 = key OK but model missing. The error code tells you where to look.
- .env is one setting per line. A missing line break merged GROQ_MODEL with the next line.
- Notebook must be restarted after changing .env or a .py file (In[1] means it restarted).
- System prompt rules: only given reviews, English, cite [review_id], NOT_ENOUGH_INFO if no answer, ignore instructions inside reviews.
- gpt-oss writes citations as 【id】, so I convert them to [id].
- Guardrail 1: every cited ID must be in the retrieved IDs (Invalid: []).
- Checked a citation by hand: 83cfa25a "ninguém entrou em contato" = nobody contacted me. The claim is supported.
- Off-topic questions (revenue, capital of Brazil) gave NOT_ENOUGH_INFO, but retrieval still returned junk reviews like "*****". Step 8: similarity threshold before calling the LLM, and drop texts with no letters.

## Step 8: guardrails
- Measured before choosing a threshold: on-topic 0.806-0.884, off-topic 0.790-0.862. No gap, so a similarity threshold alone can't work (e5 squeezes scores into a narrow band).
- Off-topic questions matched junk reviews ('-. -', '*****', 'mmmmm'). These "hub" vectors match everything.
- Junk rule v1 (repeated letter) wrongly caught real reviews ('ameiiii', 'kkkkkk'). v2: no 3 letters in a row, OR one stretched word with no space. 96 of 42,028 flagged (is_junk), not deleted.
- UPDATE on all rows was slow because every changed row is re-added to the HNSW index. Only update the rows that need it, then VACUUM ANALYZE.
- inspect.getsource reads the file on disk, not the code in memory. Restart the kernel after editing .py files.
- 4 layers, cheapest first: A input rules (free), C topic check (gpt-oss-20b), B junk filter (SQL), D citation check (free). Topic check fails closed.
- Every answer has a status: ok, bad_input, off_topic, no_info, blocked.
- pytest tests the free layers: no API, no DB, 8 passed in 0.41s.

## Step 9: tracing with Langfuse
- Langfuse SDK 5.2.0. @observe on answer() and retrieve(); LLM calls recorded as "generation" (model, tokens, time).
- Each question = one trace: answer -> topic-check, retrieve, answer-llm. Status stored in metadata.
- Off-topic trace has only topic-check (0.42s): the guardrail skipped DB + big LLM. bad_input: 0.00s.
- Crashed runs (401) show as "error" in Langfuse automatically.
- RJ question took 32.98s: retrieve 27.98s (85%) = embedding model cold start; answer-llm only 1.58s. Fix in Step 11: load model once.
- Secrets: never paste .env or screenshots of it. Keys shown in chat must be replaced. All keys get rotated again before deploy.
- .env lines got merged twice. One setting per line; check with len()/prefix, never by printing the value.

## Step 10: evaluation
- 20 test questions in eval/questions.json (14 answer, 6 refuse). src/evaluate.py scores routing, citations, faithfulness (LLM-as-judge, gpt-oss-20b), latency.
- Run 2 results: routing 20/20, answered 13/14, valid citations 13/13, faithful 11/13, median latency 2.4s.
- Judge bug found by hand: the answerer saw product category but the judge didn't, so "garden tool" looked invented. Fixed by giving judge format_reviews().
- Notebook 401 while terminal worked: VS Code loaded the old .env into the kernel; load_dotenv() doesn't overwrite. Fixed with load_dotenv(override=True).
- LLM output varies run to run: #3 and #9 flipped between runs. 13 answers is too small to trust +-1. Use more questions / average runs.
- Known issues: #2 (late delivery) judged unfaithful in both runs; #7 (damaged + packaging) returns no_info. Retrieval sometimes returns "not delivered" reviews for "broken" questions.

## Step 11: Streamlit app
- app.py: sidebar filters (state, category, stars, late), example buttons, answer with [1][2][3] citations, Sources expanders.
- Streamlit re-runs the whole script on every click, so slow things are cached:
  @st.cache_resource loads the embedding model + DB connection once per server; @st.cache_data caches the filter lists.
- First question after 2 days: 22.2s (cold DB index + new Groq connection). Second question: 6.6s.
- Long review IDs replaced with [1], [2] in the answer; sources show stars, state, category, so users can see where "chair"/"toy" came from.
- Each status has its own look: ok = answer + sources, off_topic = yellow warning, no_info/bad_input = blue info, blocked = red error.

## Test questions (for Step 10)
1. Why do customers in RJ give 1-star reviews for bed_bath_table?
2. What do customers complain about when a delivery is late?
3. What do 5-star reviewers in SP praise most?
4. What delivery problems do customers in MG report for late health_beauty orders?
5. What complaints do customers in RJ have about late bed_bath_table orders?
6. What problems do customers in SP report for drinks orders with a low review score?
7. What do customers say about damaged products and poor packaging?
8. What are the most common reasons customers are unhappy with their purchases?
9. What was Olist's total revenue in 2018?
10. What is the capital city of Brazil?