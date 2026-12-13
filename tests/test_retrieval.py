import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from corpus_data import QUERY_BANK
from retrieval import LocalRetriever

def main():
    r = LocalRetriever()
    results = []
    passed = 0
    for q in QUERY_BANK:
        hits = r.search(q["query"], top_k=3)
        got = [h["doc_id"] for h in hits]
        ok = any(e in got for e in q["expected_doc_ids"])
        passed += ok
        results.append({"id": q["id"], "query": q["query"],
                        "expected": q["expected_doc_ids"], "got_top3": got,
                        "top1": got[0] if got else None,
                        "scores": [h["score"] for h in hits],
                        "top1_citation": hits[0]["citation"] if hits else None,
                        "pass": ok})
        print(f"{q['id']} {'PASS' if ok else 'FAIL'}  expected={q['expected_doc_ids']} got={got} scores={[h['score'] for h in hits]}")
    print(f"\n{passed}/6 passed")
    out = HERE / "retrieval_test_results.md"
    lines = ["# FieldVoice retrieval test — 6-query bank (local TF-IDF, v0.1, 4 Dec 2026)",
             "", f"**Result: {passed}/6 passed.** Pass = at least one expected doc in top 3.",
             "", "| Query | Expected | Top 3 (doc_id) | Top-1 citation | Pass |",
             "|---|---|---|---|---|"]
    for res in results:
        lines.append(f"| {res['id']}: {res['query']} | {', '.join(res['expected'])} | {', '.join(res['got_top3'])} | {res['top1_citation']} | {'PASS' if res['pass'] else 'FAIL'} |")
    lines += ["", "Full scores per query:", ""]
    for res in results:
        lines.append(f"- {res['id']}: scores {res['scores']}")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out}")
    sys.exit(0 if passed == 6 else 1)

if __name__ == "__main__":
    main()
