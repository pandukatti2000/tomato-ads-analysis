"""Measures the AI analyst on the 20 questions in questions.yml.

    python eval/run_eval.py             ask all 20 questions (uses the OpenAI key)
    python eval/run_eval.py business    ask the 15 business questions instead
    python eval/run_eval.py unseen      ask 12 more questions, written after the first fixes
    python eval/run_eval.py added       ask 7 questions about the incrementality results and the root cause
    python eval/run_eval.py --expected  only show the expected answers
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from app import agent  # noqa: E402
from db import sql  # noqa: E402


def expected(item):
    if "expected_sql" in item:
        return sql(item["expected_sql"]).iloc[0, 0]
    return item.get("expected_value", item.get("expected_action"))


def is_correct(item, want, got):
    if "expected_action" in item:
        return got["status"] == want
    value = got["value"]
    if isinstance(want, str):
        return isinstance(value, str) and value.strip().lower() == want.lower()
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    # Counts must be exact. Other numbers may be rounded, and a percentage may be a fraction.
    if float(want).is_integer():
        return abs(value - want) < 0.5
    margin = 0.0051 if abs(want) < 1000 else 0.51
    return any(abs(v - float(want)) <= margin for v in (value, value * 100))


def run(item, want):
    try:
        got = agent.ask(item["question"])
    except Exception as error:
        got = {"status": "error", "value": None, "sql": "", "answer": str(error)}
    return {"question": item["question"], "expected": want if isinstance(want, str) else float(want),
            "correct": bool(is_correct(item, want, got)),
            **{k: got[k] for k in ("status", "value", "answer", "sql")}}


def main():
    name = next((n for n in ("business", "unseen", "added") if n in sys.argv), "questions")
    items = yaml.safe_load((HERE / f"{name}.yml").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(4) as pool:
        wants = list(pool.map(expected, items))
        if "--expected" in sys.argv:
            for item, want in zip(items, wants):
                print(f"{want!s:>22}  {item['question']}")
            return
        results = list(pool.map(run, items, wants))
    for r in results:
        print("ok   " if r["correct"] else "WRONG", r["question"], "| expected", r["expected"], "| got", r["value"], r["status"])
    print(f"\n{sum(r['correct'] for r in results)} of {len(results)} correct")
    (HERE / f"{name}_results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
