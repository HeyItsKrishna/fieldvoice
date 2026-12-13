"""Calibrate the AlloyDB "is there an SOP for this?" threshold.

retrieval.py treats cosine >= 0.25 as a match. That number came from the
TF-IDF retriever; embedding cosine scores sit on a different scale, so off-topic
questions can clear 0.25 and get "answered". This prints real scores for
in-scope and out-of-scope questions so you can pick the cut-off.

Run where alloydb_ingest.py --test works (same network path to AlloyDB):
    python scripts/calibrate_threshold.py
Then deploy with:  --update-env-vars ALLOYDB_MATCH_THRESHOLD=<suggested>
It also reports the stored vector size: if the table is vector(3072) but queries
are embedded at 768, every AlloyDB search errors and the app silently falls
back to TF-IDF.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]
from retrieval import AlloyDBRetriever  # noqa: E402

IN_SCOPE = [
    "Pump P-103 vibration is high, what do I do?", "What fixed P-103 vibration last time?",
    "Is there a seal leak fix for P-103?", "What is the torque for the gland bolts?",
    "Do we have a 55 mm seal?", "P-104 motor is overheating", "The oil in P-102 looks milky",
    "What's the vibration limit?", "How do I do lockout tagout?", "P-103 is making a gravel noise",
]
OFF_SCOPE = [
    "How do I calibrate the boiler pressure gauge?", "What's the lunch menu today?",
    "How do I replace the conveyor belt on line 4?", "Is compressor C-201 due for service?",
    "How do I reset the chiller on unit 5?", "Who won the cricket match?",
    "How do I weld a stainless flange?", "What's the weather in Hyderabad?",
]


def main():
    r = AlloyDBRetriever()
    conn = r._connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT vector_dims(embedding), count(*) FROM fieldvoice_chunks GROUP BY 1")
        print("stored vectors (dims, rows):", cur.fetchall())
    finally:
        conn.close()
    print("query embedding dims:", len(r._embed("test")))
    ins, offs = [], []
    for label, qs, bucket in (("IN ", IN_SCOPE, ins), ("OFF", OFF_SCOPE, offs)):
        for q in qs:
            hits = r.search(q, top_k=1)
            s = hits[0]["score"] if hits else 0.0
            bucket.append(s)
            print(f"{label} {s:.3f} {hits[0]['citation'] if hits else '-':<14} {q}")
    lo_in, hi_off = min(ins), max(offs)
    print(f"\nlowest in-scope {lo_in:.3f} | highest off-scope {hi_off:.3f}")
    if lo_in > hi_off:
        print(f"suggested ALLOYDB_MATCH_THRESHOLD={(lo_in + hi_off) / 2:.3f}")
    else:
        print("Overlap: no clean cut. Use a value just above the highest off-scope score and rely on "
              "the system instruction (model must judge whether the passages answer the question).")


if __name__ == "__main__":
    main()
