"""Step 10: run the test questions and score the system."""
import csv
import json
import statistics
import time

from langfuse import get_client
from src.config import settings
from src.generate import answer, get_client_groq, format_reviews
from src.retrieve import get_model

JUDGE_PROMPT = """You check answers for faithfulness.
You get customer reviews (in Portuguese) and an English answer whose bullet points
cite review IDs in [brackets].
Reply FAITHFUL if every bullet point is supported by the review(s) it cites.
Reply UNFAITHFUL if any bullet claims something its cited review does not say.
Reply with exactly one word: FAITHFUL or UNFAITHFUL."""


def judge(answer_text, reviews):
    """LLM-as-judge: is every bullet supported by the review it cites?"""
    reviews_text = format_reviews(reviews)
    resp = get_client_groq().chat.completions.create(
        model=settings.GUARD_MODEL,
        messages=[
            {"role": "system", "content": JUDGE_PROMPT},
            {"role": "user", "content": f"Reviews:\n{reviews_text}\n\nAnswer:\n{answer_text}"},
        ],
        temperature=0,
        reasoning_effort="low",
        max_completion_tokens=512,
    )
    verdict = (resp.choices[0].message.content or "").strip().upper()
    return verdict.startswith("FAITHFUL")

def main():
    with open("eval/questions.json", encoding="utf-8") as f:
        questions = json.load(f)

    print("Loading embedding model first, so it doesn't count as question latency...")
    get_model()

    rows = []
    for i, item in enumerate(questions, 1):
        start = time.perf_counter()
        res = answer(item["question"], **item.get("filters", {}))
        secs = round(time.perf_counter() - start, 2)

        routed = "answer" if res["status"] in ("ok", "no_info", "blocked") else "refuse"
        passed = routed == item["expect"]
        faithful = judge(res["answer"], res["reviews"]) if res["status"] == "ok" else None

        rows.append({
            "question": item["question"],
            "expect": item["expect"],
            "status": res["status"],
            "routing_pass": passed,
            "n_cited": len(res["cited"]),
            "invalid_citations": len(res["invalid"]),
            "faithful": faithful,
            "seconds": secs,
        })
        print(f"{i:2}. {'PASS' if passed else 'FAIL'} [{res['status']:9}] "
              f"{secs:5.1f}s faithful={faithful} | {item['question'][:55]}")
        time.sleep(3)  # stay under Groq's free rate limit

    # ---- summary ----
    answered = [r for r in rows if r["status"] == "ok"]
    should_answer = [r for r in rows if r["expect"] == "answer"]
    latencies = [r["seconds"] for r in rows]

    print("\n===== RESULTS =====")
    print(f"Routing accuracy:   {sum(r['routing_pass'] for r in rows)}/{len(rows)}")
    print(f"Answered (ok):      {len(answered)}/{len(should_answer)} on-topic questions")
    print(f"Valid citations:    {sum(r['invalid_citations'] == 0 for r in answered)}/{len(answered)}")
    print(f"Faithful (judge):   {sum(bool(r['faithful']) for r in answered)}/{len(answered)}")
    print(f"Latency median:     {statistics.median(latencies):.1f}s   max: {max(latencies):.1f}s")

    with open("eval/results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print("Saved eval/results.csv")
    get_client().flush()


if __name__ == "__main__":
    main()