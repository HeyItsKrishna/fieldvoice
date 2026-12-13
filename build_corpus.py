import json
from pathlib import Path

HERE = Path(__file__).parent
import sys
sys.path.insert(0, str(HERE))
from corpus_data import DOCS, INVENTORY, QUERY_BANK

def chunks_for(doc):
    out = []
    for s in doc["sections"]:
        out.append({
            "chunk_id": f"{doc['doc_id']}-{s['label']}",
            "doc_id": doc["doc_id"],
            "doc_type": doc["type"],
            "title": doc["title"],
            "equipment": doc["equipment"],
            "section": s["label"],
            "citation": f"{doc['doc_id']} {s['label']}" if s["label"].startswith("§") else doc["doc_id"],
            "text": s["text"],
        })
    return out

def main():
    docs_out = []
    all_chunks = []
    for d in DOCS:
        text = " ".join(s["text"] for s in d["sections"])
        docs_out.append({**d, "text": text})
        all_chunks.extend(chunks_for(d))

    inv_text = "; ".join(
        f"{p['part']} {p['part_no']} fits {p['fits']}: {p['stock']} {p['unit']} in Bay 3, {p['status']}"
        + (f", ETA {p['eta']}" if p.get("eta") else "")
        for p in INVENTORY
    )
    all_chunks.append({
        "chunk_id": "FV-INV-01-all", "doc_id": "FV-INV-01", "doc_type": "INVENTORY",
        "title": "Bay 3 inventory — spare parts stock (Hyderabad Plant, Unit 2)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "section": "all", "citation": "FV-INV-01", "text": inv_text,
    })
    (HERE / "corpus.json").write_text(json.dumps(
        {"plant": "Hyderabad Plant — Unit 2 (fictional, synthetic)", "supervisor": "R. Sharma",
         "doc_count": len(DOCS), "chunk_count": len(all_chunks),
         "docs": docs_out, "chunks": all_chunks, "query_bank": QUERY_BANK}, indent=2), encoding="utf-8")
    (HERE / "inventory.json").write_text(json.dumps(INVENTORY, indent=2), encoding="utf-8")

    lines = ["# FieldVoice — Corpus (FINAL, v0.1, 4 Dec 2026)",
             "",
             "**ALL data below is FICTIONAL and SYNTHETIC.** Plant: Hyderabad Plant — Unit 2 (Packaging & Utilities), fictional. Equipment: centrifugal process pumps P-101 to P-106, motors M-101 to M-106. Demo pump: P-103. Supervisor: R. Sharma, Shift Supervisor, Unit 2. Stores: Bay 3. Safety: Lockout-Tagout (LOTO) mandatory before any hands-on work. Citation format: `FV-SOP-03 §4` / `FV-TKT-104`.",
             "",
             f"**Total: {len(DOCS)} documents ({sum(1 for d in DOCS if d['type']=='SOP')} SOPs + {sum(1 for d in DOCS if d['type']=='TICKET')} tickets + {sum(1 for d in DOCS if d['type']=='MANUAL')} manual excerpts + {sum(1 for d in DOCS if d['type']=='SAFETY')} safety notes) + 1 inventory table. {len(all_chunks)} chunks.** Within the 20–30 range for the prototype scope.",
             "",
             "## Inventory (Bay 3) — exact stock, loaded as data by the spare-part tool",
             ""]
    for p in INVENTORY:
        eta = f", ETA {p['eta']}" if p.get("eta") else ""
        lines.append(f"- **{p['part_no']}** — {p['part']}, fits {p['fits']}: **{p['stock']} {p['unit']}**, {p['status']}{eta}")
    lines += ["", "## Documents", ""]
    for d in DOCS:
        lines.append(f"### {d['doc_id']} — {d['title']}")
        lines.append(f"**{d['rev']}.** Equipment: {', '.join(d['equipment'])}.")
        for s in d["sections"]:
            lines.append(f"{s['label']} {s['text']}")
        lines.append("")
    lines += ["## Demo query bank", ""]
    for q in QUERY_BANK:
        lines.append(f"{q['id']}. \"{q['query']}\" → {', '.join(q['expected_doc_ids'])} — {q['expected_answer']}")
    (HERE / "FieldVoice-corpus-final.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"docs={len(DOCS)} chunks={len(all_chunks)} inventory={len(INVENTORY)}")
    print("wrote corpus.json, inventory.json, FieldVoice-corpus-final.md")

if __name__ == "__main__":
    main()
