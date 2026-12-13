"""v0.3.5 checks (no GCP needed): pump inference (fix 9), seal ETA (fix 10),
no part codes to the model (fix 11), language mirroring support (fix 12).
Run:  python -I tests/test_v035.py
"""
import asyncio
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from agent import FieldVoiceAgent  # noqa: E402
from live_tools import LiveToolbox, spoken_decision  # noqa: E402
from prompts import LIVE_SYSTEM_INSTRUCTION, TOOL_DECLARATIONS  # noqa: E402
from retrieval import LocalRetriever  # noqa: E402
from spoken import spoken_text  # noqa: E402

results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


CODE = re.compile(r"FV-[A-Z]{3}-\d+|§|BRG-|SEL-|IMP-|CPL-|OIL-|\b6205\b|\b6308\b")


async def main():
    agent = FieldVoiceAgent(retriever=LocalRetriever())

    # ---------- fix 9: text mode never assumes P-103 ----------
    r = agent.ask("Do we have a 55 mm seal?")
    esc = [a for a in r["actions"] if a["action"] == "escalate"]
    check("55 mm seal: no pump assumed, candidates from part fit", r["equipment"] is None
          and r["equipment_candidates"] == ["P-105", "P-106"], r["equipment_basis"])
    check("55 mm seal: answer asks which pump", r["ask_pump"] and "P-105 or P-106" in r["answer"], r["ask_pump"])
    done = agent.confirm(esc[0]["preview_id"], True)
    check("55 mm seal escalation is NOT logged against P-103",
          done["executed"] and "P-103" not in done["result"]["equipment"], done["result"]["equipment"])
    r = agent.ask("P-106 needs a 55 mm seal, do we have one?")
    check("named pump wins (P-106)", r["equipment"] == "P-106"
          and [a["payload"]["equipment"] for a in r["actions"] if a["action"] == "escalate"] == ["P-106"])
    r = agent.ask("Is there a seal leak fix?")
    check("no pump -> no ticket proposed, asks instead", not [a for a in r["actions"] if a["action"] == "raise_ticket"]
          and r["ask_pump"], r["ask_pump"])
    r = agent.ask("Do we have a 45 mm mechanical seal in stock?")
    check("plain stock question does not nag for a pump", r["ask_pump"] is None)
    r = agent.ask("What's the lunch menu today?")
    check("no-match escalation is 'pump not named', not P-103",
          [a["payload"]["equipment"] for a in r["actions"]] == ["Unit 2 (pump not named)"])

    # ---------- fix 10: ETA 22 Dec 2026 ----------
    inv = json.loads((ROOT / "inventory.json").read_text())
    corpus = (ROOT / "corpus.json").read_text()
    check("inventory ETA is 22 Dec 2026", next(p for p in inv if p["part_no"] == "SEL-M55-CARB")["eta"] == "22 Dec 2026")
    check("corpus has no 5 Dec date", not re.search(r"\b5 Dec\b", corpus))
    chunks = json.loads(corpus)["chunks"]
    t115 = [spoken_text(c) for c in chunks if c["doc_id"] == "FV-TKT-115"]
    check("spoken ETA in plain words", sum("twenty-second December" in t for t in t115) == 2, t115[1])

    events = []

    async def emit(o):
        events.append(o)

    tb = LiveToolbox(agent, "local-tfidf", emit)
    s = await tb.check_stock("55 mm seal")
    check("check_stock: expected date in words, no code fields", s["items"][0]["expected"] == "twenty-second December"
          and "read_code_as" not in json.dumps(s) and "SEL-" not in json.dumps(s), s["items"][0])

    # ---------- fix 11: no part codes reach the model; screen keeps them ----------
    q2 = await tb.search_knowledge("pump vibration high last time fix", "P-103")
    model_text = json.dumps(q2, ensure_ascii=False)
    check("Q2: nothing the model reads contains 6205 or a part code", q2["match"] and not CODE.search(model_text)
          and "parts" not in q2)
    ev = [e for e in events if e["type"] == "evidence"][-1]
    check("Q2: evidence panel keeps the exact BRG-6205-2RS", any("BRG-6205-2RS" in h["text"] for h in ev["hits"]))
    leaks = [c["chunk_id"] for c in chunks if CODE.search(spoken_text(c))]
    check("all 96 chunks: spoken view has no codes or bearing numbers", not leaks, str(leaks[:3]))
    s = await tb.check_stock("bearing")
    check("bearing stock: named by pump fit, no 6205/6308", all(i["name"] == "the bearing" for i in s["items"])
          and not re.search(r"6205|6308", json.dumps(s)), [i["fits"] for i in s["items"]])

    # ---------- fix 12: language support ----------
    r = await tb.search_knowledge("पी-103 में कंपन ज़्यादा है")
    check("Hindi search query refused: must be English", r.get("ok") is False and "English" in r["error"])
    r = await tb.check_stock("55 మిల్లీమీటర్ సీల్")
    check("Telugu stock query refused: must be English", r.get("ok") is False)
    r = await tb.search_knowledge("P-103 high vibration last fix")
    check("same question in English: grounded match", r["match"] is True)
    tb.note_user_speech("क्या मैं ट्रिप बायपास कर सकता हूँ?")
    r = await tb.search_knowledge("P-103 low suction trip")
    check("bypass asked in Hindi is refused even with a neutral English query", r["match"] is False and r.get("refused"))

    yes = ["yes", "Yes, go ahead.", "confirm", "haan", "haan ji, kar do", "हाँ", "हां, कर दो", "जी हाँ",
           "avunu", "sare", "అవును", "సరే, చేయండి", "Theek hai... haan."]
    no = ["no", "cancel", "nahi", "नहीं", "मत करो", "vaddu", "వద్దు", "ఆగండి", "yes... no wait"]
    none = ["", "hmm", "uh", "hmm... hmm", "[noise]", "the pump is noisy", "हम्म", "um P-103"]
    check("clear yes in English / Hindi / Telugu accepted", all(spoken_decision(t) == "yes" for t in yes),
          str([t for t in yes if spoken_decision(t) != "yes"]))
    check("no / cancel in all three languages", all(spoken_decision(t) == "no" for t in no),
          str([t for t in no if spoken_decision(t) != "no"]))
    check("silence, noise and 'hmm' never count as yes", all(spoken_decision(t) is None for t in none),
          str([t for t in none if spoken_decision(t) is not None]))

    pv = await tb.escalate("P-106", "55 mm seal out of stock")
    tb.mark_readback_done()
    await asyncio.sleep(0.01)
    tb.note_user_speech("हम्म")
    r = await tb.confirm_action(pv["preview_id"])
    check("server confirm gate rejects 'hmm'", r["ok"] is False)
    tb.note_user_speech("అవును, చేయండి")
    r = await tb.confirm_action(pv["preview_id"])
    check("server confirm gate accepts Telugu 'avunu'", r["ok"] is True)

    S = LIVE_SYSTEM_INSTRUCTION
    check("'Speak English only' removed; LANGUAGE rules present", "English only" not in S and "LANGUAGE" in S
          and "Tool calls are always in English" in S)
    check("Hindi and Telugu safety lines present", "पहले लॉकआउट-टैगआउट करें" in S and "ముందుగా లాకౌట్-ట్యాగౌట్ చేయండి" in S
          and "अंदाज़ा नहीं" in S and "ఊహించి చెప్పను" in S)
    check("confirm words in all three languages in the instruction", all(w in S for w in ("haan", "avunu", "sare", "go ahead")))
    check("no read_code_as anywhere in the prompt or tools", "read_code_as" not in S + json.dumps(
        [d.model_dump(mode="json", exclude_none=True) for d in TOOL_DECLARATIONS]))

    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
