"""Step 11: web app for the Olist Review Insights Assistant."""
import time

import streamlit as st

from src.generate import answer
from src.retrieve import get_conn, get_model

st.set_page_config(page_title="Olist Review Insights", page_icon="🛒", layout="wide")


@st.cache_resource(show_spinner="Loading the embedding model (first visit only)...")
def warm_up():
    """Load the slow things once per server, not once per question."""
    get_model()
    get_conn()
    return True


@st.cache_data(ttl=3600)
def filter_options():
    with get_conn().cursor() as cur:
        cur.execute("SELECT DISTINCT customer_state FROM review_docs "
                    "WHERE customer_state IS NOT NULL ORDER BY 1")
        states = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT DISTINCT product_category FROM review_docs "
                    "WHERE product_category IS NOT NULL ORDER BY 1")
        categories = [r[0] for r in cur.fetchall()]
    return states, categories


warm_up()
states, categories = filter_options()

st.title("🛒 Olist Review Insights Assistant")
st.caption("Ask questions about 42,000 real Brazilian e-commerce reviews. "
           "Answers are in English, built only from the reviews, with sources you can check.")

# ---- sidebar filters ----
with st.sidebar:
    st.header("Filters")
    state = st.selectbox("Customer state", ["Any"] + states)
    category = st.selectbox("Product category", ["Any"] + categories)
    ratings = st.multiselect("Star rating", [1, 2, 3, 4, 5])
    late_only = st.checkbox("Only late deliveries")
    st.divider()
    st.caption("pgvector · multilingual-e5 · Groq gpt-oss · Langfuse")

# ---- question input ----
EXAMPLES = [
    "Why do customers complain about late deliveries?",
    "What do 5-star reviewers praise most?",
    "Did products arrive broken?",
]
run = False
st.write("**Try an example:**")
for col, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
    if col.button(example, use_container_width=True):
        st.session_state["question"] = example
        run = True

question = st.text_input("Your question", key="question",
                         placeholder="e.g. What do customers say about packaging?")
if st.button("Ask", type="primary"):
    run = True

# ---- answer ----
if run and question:
    filters = {
        "state": None if state == "Any" else state,
        "category": None if category == "Any" else category,
        "ratings": ratings or None,
        "late_only": late_only,
    }
    start = time.perf_counter()
    with st.spinner("Searching reviews and writing an answer..."):
        res = answer(question, **filters)
    secs = time.perf_counter() - start

    status = res["status"]
    if status == "ok":
        text = res["answer"]
        for n, rid in enumerate(res["cited"], 1):
            text = text.replace(rid, str(n))  # long IDs -> [1], [2], ...
        st.markdown(text)
        st.caption(f"Answered in {secs:.1f}s from {len(res['reviews'])} retrieved reviews.")

        st.subheader("Sources")
        by_id = {r["review_id"]: r for r in res["reviews"]}
        for n, rid in enumerate(res["cited"], 1):
            r = by_id[rid]
            label = f"[{n}] {'⭐' * r['review_score']} · {r['customer_state']} · {r['product_category']}"
            with st.expander(label):
                st.write(r["review_text"])
                st.caption(f"Review ID {rid} · similarity {r['similarity']} · late: {r['is_late']}")
    elif status == "off_topic":
        st.warning(res["answer"])
    elif status in ("bad_input", "no_info"):
        st.info(res["answer"])
    else:
        st.error(res["answer"])