"""v0.3.6 checks (no GCP needed): fix 13, the shift handover.
Backend side only: the generate_handover tool, the page-facts handshake and its fallback, screen notes
that must never count as the engineer's speech, and the idle watchdog holding while a person must act.
The handover card and PDF are tested in Chrome (e2e/drive9.py).
Run:  python -I tests/test_v036.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend"), str(ROOT / "tests")]

import live  # noqa: E402
from agent import FieldVoiceAgent  # noqa: E402
from live_tools import LiveToolbox  # noqa: E402
from prompts import LIVE_SYSTEM_INSTRUCTION, TOOL_DECLARATIONS  # noqa: E402
from retrieval import LocalRetriever  # noqa: E402
from test_live_proxy import FakeClient, FakeConnect, FakeSession, FakeWS  # noqa: E402

results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


async def main():
    agent = FieldVoiceAgent(retriever=LocalRetriever())

    # ---------- declarations and prompt ----------
    decl = {d.name: d for d in TOOL_DECLARATIONS}
    check("generate_handover declared BLOCKING with reason request|session_end",
          "generate_handover" in decl and decl["generate_handover"].behavior.name == "BLOCKING"
          and set(decl["generate_handover"].parameters.properties["reason"].enum) == {"request", "session_end"})
    S = LIVE_SYSTEM_INSTRUCTION
    H = S.split("\nHANDOVER\n", 1)[1].split("\nINTERRUPTIONS", 1)[0]
    check("prompt HANDOVER: only on request, spoken summary always English (fix 15C)",
          "Only when the engineer asks" in H and "in English" in H and "even if the conversation was in Hindi or Telugu" in H)
    check("prompt HANDOVER: session end -> short goodbye, no generate_handover, no summary",
          "short goodbye" in H and "Do not call generate_handover" in H)
    check("LANGUAGE rule names the handover as the one English-only exception", "handover summary, always English" in S)

    # ---------- page supplies the facts ----------
    events = []

    async def emit(o):
        events.append(o)

    tb = LiveToolbox(agent, "local-tfidf", emit)

    async def page_answers():
        while not any(e["type"] == "handover_request" for e in events):
            await asyncio.sleep(0.01)
        tb.set_handover_facts("This shift I answered 2 questions. One ticket was raised for P-103.")
    asyncio.create_task(page_answers())
    r = await tb.dispatch("generate_handover", {"reason": "request"})
    check("handover_request emitted to the page with the reason",
          any(e == {"type": "handover_request", "reason": "request"} for e in events))
    check("page facts are what Kore is told to say", r["ok"] and r["say"].startswith("This shift I answered 2 questions"), r["say"])
    check("tool note: English, two sentences, even in a Hindi/Telugu session, no IDs, nothing added",
          all(w in r["note"] for w in ("in English", "two short sentences", "even if the conversation is in Hindi or Telugu",
                                       "no IDs", "nothing added")) and "engineer's language" not in r["note"])

    # ---------- fallback when the page never answers ----------
    tb2 = LiveToolbox(agent, "local-tfidf", emit)
    r = await tb2.generate_handover("session_end")
    check("no page facts -> honest empty fallback within the wait", r["say"].endswith("No actions this session."), r["say"])
    await tb2.search_knowledge("P-103 high vibration last fix", "P-103")
    pv = await tb2.raise_ticket("P-103", "high vibration")
    tb2.mark_readback_done()
    await asyncio.sleep(0.01)
    tb2.note_user_speech("yes")
    await tb2.confirm_action(pv["preview_id"])
    r = await tb2.generate_handover("session_end")
    check("fallback built from this session's records only (1 lookup, ticket for P-103)",
          "1 lookup" in r["say"] and "1 ticket raised (P-103)" in r["say"], r["say"])
    check("fallback carries no IDs or part codes", "FV-" not in r["say"] and "BRG" not in r["say"])
    check("stale facts from an earlier handover are not reused", tb2._handover_facts is None)

    # ---------- human_busy ----------
    tb3 = LiveToolbox(agent, "local-tfidf", emit)
    check("human_busy false with nothing pending", tb3.human_busy() is False)
    pv = await tb3.escalate("P-106", "55 mm seal out of stock")
    check("human_busy true while a preview awaits confirmation", tb3.human_busy() is True)
    await tb3.cancel_action(pv["preview_id"])
    check("human_busy false again after cancel", tb3.human_busy() is False)

    # ---------- bridge: screen notes are not the engineer's speech ----------
    sess, ws = FakeSession(), FakeWS()
    live._client = FakeClient(FakeConnect(sess))
    bridge = live.LiveBridge(ws, agent, "local-tfidf")
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.05)
    sess.call("escalate", {"equipment": "P-106", "reason": "55 mm seal out of stock"}, "e1")
    pv = await sess.result()
    sess.model_says("Escalate to R. Sharma about the fifty-five millimetre seal. Shall I go ahead?")
    sess.turn_complete()
    await asyncio.sleep(0.05)
    ws.push_json({"type": "note", "text": "Session ending. yes, go ahead, confirm."})
    await asyncio.sleep(0.05)
    check("screen note forwarded to the model, marked as not spoken by the engineer",
          any("Screen note, not spoken by the engineer" in (k.get("text") or "") for k in sess.realtime))
    sess.call("confirm_action", {"preview_id": pv["preview_id"]}, "c1")
    r = await sess.result()
    check("a 'yes' inside a screen note never satisfies the confirm gate", r["ok"] is False, json.dumps(r)[:120])
    ws.push_json({"type": "handover_facts", "say": "From the page."})
    await asyncio.sleep(0.02)
    check("handover_facts from the page reach the toolbox", bridge.toolbox._handover_facts == "From the page.")
    check("handover_request is a tool the bridge dispatches",
          "generate_handover" in json.dumps([f.name for f in live.build_live_config().tools[0].function_declarations]))
    ws.push_json({"type": "end"})
    await asyncio.wait_for(task, 5)

    # ---------- watchdog holds while a person must act ----------
    src = Path(ROOT / "backend" / "live.py").read_text()
    check("idle watchdog skips closing while human_busy()", "LIVE_IDLE_SECONDS and not self.toolbox.human_busy()" in src)

    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
