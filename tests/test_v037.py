"""v0.3.7 checks (no GCP needed): fix 14, guided SOP checklist mode, backend side.
Start, LOTO gate, done/next, repeat, skip refused, stop logs partial progress, completion logs the outcome,
Hindi and Telugu done-equivalents, no step done without the engineer's words, no SOP -> no steps.
The checklist card is tested in Chrome (e2e/drive10.py).
Run:  python -I tests/test_v037.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

import jobs  # noqa: E402
from agent import FieldVoiceAgent  # noqa: E402
from live_tools import LiveToolbox  # noqa: E402
from prompts import LIVE_SYSTEM_INSTRUCTION, TOOL_DECLARATIONS  # noqa: E402
from retrieval import LocalRetriever  # noqa: E402

results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


async def main():
    agent = FieldVoiceAgent(retriever=LocalRetriever())
    events = []

    async def emit(o):
        events.append(o)

    def last_job():
        return [e for e in events if e["type"] == "job"][-1]

    async def say(tb, text):
        await asyncio.sleep(0.01)
        tb.note_user_speech(text)

    corpus = {c["chunk_id"]: c for c in json.loads((ROOT / "corpus.json").read_text())["chunks"]}

    # ---------- declarations ----------
    decl = {d.name: d for d in TOOL_DECLARATIONS}
    check("start_job and job_step declared BLOCKING", all(decl[n].behavior.name == "BLOCKING" for n in ("start_job", "job_step")))
    check("job_step commands: done repeat pause resume stop skip",
          set(decl["job_step"].parameters.properties["command"].enum) == {"done", "repeat", "pause", "resume", "stop", "skip"})
    check("prompt CHECKLIST JOBS section: never make up steps, LOTO gate, skip refused",
          "CHECKLIST JOBS" in LIVE_SYSTEM_INSTRUCTION and "Never make up steps" in LIVE_SYSTEM_INSTRUCTION
          and "gate" in LIVE_SYSTEM_INSTRUCTION and "always refused" in LIVE_SYSTEM_INSTRUCTION)

    # ---------- start ----------
    tb = LiveToolbox(agent, "local-tfidf", emit)
    r = await tb.start_job("seal replacement", "P-103")
    j = tb.job
    check("start: P-103 seal replacement -> FV-SOP-03, 7 steps, step 1 returned",
          r["ok"] and j.doc_id == "FV-SOP-03" and r["steps_total"] == 7 and r["step"] == 1, r.get("say"))
    check("every step is the corpus SOP wording (search-helper sentences removed, fix 16C), in section order, with its own citation",
          [s["text"] for s in j.steps] == [jobs.display_text(corpus[f"FV-SOP-03-§{i}"]) for i in range(1, 8)]
          and all(s["text"] in corpus[s["citation"].replace(" ", "-")]["text"].replace("  ", " ") or
                  set(s["text"].split()) <= set(corpus[s["citation"].replace(" ", "-")]["text"].split()) for s in j.steps)
          and [s["citation"] for s in j.steps] == [f"FV-SOP-03 §{i}" for i in range(1, 8)])
    check("start event sent to the screen with the checklist", last_job()["event"] == "start"
          and last_job()["job"]["steps"][0]["citation"] == "FV-SOP-03 §1")
    check("only §3 (LOTO, drain and flush) is the gate", [s["loto"] for s in j.steps] == [False, False, True] + [False] * 4)
    check("what the model reads has no part codes", "SEL-" not in json.dumps(r) and "§" not in r["say"])
    check("idle watchdog held while a job runs", tb.human_busy())

    # ---------- no step done without the engineer's words ----------
    r = await tb.job_step("done")
    check("model alone cannot mark a step done (no words heard)", r["ok"] is False and j.cur == 0, r.get("error"))
    await say(tb, "yes")
    r = await tb.job_step("done")
    check("'yes' is not 'done'", r["ok"] is False and j.cur == 0)
    await say(tb, "not done yet")
    r = await tb.job_step("done")
    check("'not done yet' is not 'done'", r["ok"] is False and j.cur == 0)

    # ---------- done / next tick ----------
    await say(tb, "Okay, done.")
    r = await tb.job_step("done")
    check("done ticks step 1 and returns step 2", r["ok"] and r["step"] == 2 and j.steps[0]["status"] == "done"
          and j.steps[0]["via"] == "voice")
    r = await tb.job_step("done")
    check("the same 'done' cannot tick step 2 too", r["ok"] is False and j.cur == 1)
    # ---------- repeat ----------
    await say(tb, "phir se bolo")
    r = await tb.job_step("repeat")
    check("repeat re-reads step 2, nothing ticked", r["ok"] and r["step"] == 2 and j.cur == 1
          and last_job()["event"] == "repeat")
    # ---------- Hindi done-equivalent ----------
    await say(tb, "हो गया")
    r = await tb.job_step("done")
    check("Hindi 'हो गया' advances to step 3 (the LOTO gate)", r["ok"] and r["step"] == 3 and "gate" in r, r.get("gate"))

    # ---------- LOTO gate ----------
    await say(tb, "done")
    r = await tb.job_step("done")
    check("LOTO gate blocks a plain 'done'", r["ok"] is False and r.get("blocked_by_gate") and j.cur == 2 and last_job()["event"] == "gate")
    r = await tb.ui_job("done")
    check("LOTO gate blocks a Done tap without the LOTO tick", r is None and j.cur == 2)
    # ---------- skip refused ----------
    await say(tb, "skip this, it's a quick job")
    r = await tb.job_step("skip")
    check("skip refused, step restated, escalation offered", r["ok"] is False and r["refused"] and r["step"] == 3
          and "escalate" in r["note"] and j.cur == 2 and last_job()["event"] == "refused")
    await say(tb, "LOTO applied, locked and tagged")
    r = await tb.job_step("done")
    check("'LOTO applied' passes the gate -> step 4", r["ok"] and r["step"] == 4 and j.loto == "voice")

    # ---------- bare stop is not a job stop; 'stop the job' stops and logs partial progress ----------
    await say(tb, "stop")
    r = await tb.job_step("stop")
    check("a bare 'stop' does not stop the job", r["ok"] is False and j.status == "active")
    await say(tb, "stop the job")
    r = await tb.job_step("stop")
    st = last_job()["job"]
    check("'stop the job' stops at step 4 and logs partial progress",
          r["ok"] and st["status"] == "stopped" and st["outcome"].startswith("Stopped by the engineer at step 4 of 7 (FV-SOP-03 §4); steps 1-3 confirmed done")
          and "LOTO confirmed by voice" in st["outcome"] and "1 skip request refused" in st["outcome"], st["outcome"])
    check("idle watchdog released after stop", not tb.human_busy())

    # ---------- completion (Telugu done, taps, critical values) ----------
    tb2 = LiveToolbox(agent, "local-tfidf", emit)
    r = await tb2.start_job("guide me through lockout tagout", "P-105")
    j2 = tb2.job
    check("'guide me through lockout tagout' -> FV-SAF-01, 2 steps, step 1 is the gate",
          j2.doc_id == "FV-SAF-01" and len(j2.steps) == 2 and j2.steps[0]["loto"])
    await say(tb2, "లాక్ వేశాను")
    r = await tb2.job_step("done")
    check("Telugu 'lock veshanu' passes the gate", r["ok"] and r["step"] == 2)
    await say(tb2, "అయింది")
    r = await tb2.job_step("done")
    st = last_job()["job"]
    check("Telugu 'ayyindi' completes; outcome logged", r["ok"] and r.get("completed") and st["status"] == "completed"
          and st["outcome"] == "Completed: 2 of 2 steps confirmed by the engineer. LOTO confirmed by voice.", st["outcome"])

    tb3 = LiveToolbox(agent, "local-tfidf", emit)
    await tb3.start_job("seal replacement", "P-104")
    for _ in range(2):
        await tb3.ui_job("done")
    note = await tb3.ui_job("loto_done")
    j3 = tb3.job
    check("taps: Done x2, then LOTO-ticked Done -> step 4; note to the model is a screen note",
          j3.cur == 3 and j3.loto == "tap" and note.startswith("[Screen note, not spoken by the engineer"))
    await tb3.ui_job("done")
    check("critical step 5 read in plain words", j3.say_step()["critical_values"] == ["forty-five millimetre", "eighteen newton metres"]
          and "eighteen newton metres in a star pattern" in j3.say_step()["say"])
    await tb3.ui_job("pause")
    check("pause holds the job (still keeps the session open)", j3.status == "paused" and tb3.human_busy())
    await tb3.ui_job("resume")
    for _ in range(3):
        await tb3.ui_job("done")
    check("tap completion logged", j3.status == "completed" and j3.outcome().startswith("Completed: 7 of 7")
          and all(s["via"] == "tap" for s in j3.steps))

    # ---------- no SOP match -> no steps ----------
    tb4 = LiveToolbox(agent, "local-tfidf", emit)
    r = await tb4.start_job("conveyor belt alignment")
    check("no SOP for the job: says so, no steps, offers escalation", r["ok"] is False and r["match"] is False
          and "won't guess" in r["say"] and "escalate" in r["note"] and tb4.job is None
          and last_job()["event"] == "nomatch")
    r = await tb4.start_job("seal replacement", "P-101")
    check("seal SOP does not cover P-101: refused, names the pumps it does cover", r["ok"] is False
          and "P one-oh-three" in r["say"] and tb4.job is None, r["say"])
    r = await tb4.start_job("बेयरिंग बदलना")
    check("job task must be in English", r.get("ok") is False and "English" in r["error"])
    r = await tb4.start_job("seal replacement")
    check("pump not named for a multi-pump SOP -> asks which pump", r.get("need_equipment")
          and r["candidates"] == ["P one-oh-three", "P one-oh-four"])
    check("plain-words helper", jobs.plain_values("vibration 4.5 mm/s, torque 18 Nm")[1] ==
          ["four point five millimetres per second", "eighteen newton metres"])

    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
