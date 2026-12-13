"""v0.3.9 checks (no GCP needed), fix 16:
A  a running checklist survives a reconnect: rebuilt from the SOP at the same step, only confirmed steps ticked,
   LOTO gate state kept; anything inconsistent refused (the page then logs the job as not finished).
B  the pre-LOTO steps are known to the page (gate_step) and Kore is told once that they are inspection only.
C  checklist steps show and speak clean SOP wording; the search corpus and retrieval are unchanged.
The card, the badge and the reconnect are tested in Chrome (e2e/drive12.py).
Run:  python -I tests/test_v039.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend"), str(ROOT / "tests")]

import jobs  # noqa: E402
import live  # noqa: E402
from agent import FieldVoiceAgent  # noqa: E402
from live_tools import LiveToolbox  # noqa: E402
from retrieval import LocalRetriever  # noqa: E402
from spoken import _FILLER_RE  # noqa: E402
from test_live_proxy import FakeClient, FakeConnect, FakeSession, FakeWS  # noqa: E402

results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def helper_in(t):
    return any(rx.search(t) for rx in _FILLER_RE)


async def main():
    agent = FieldVoiceAgent(retriever=LocalRetriever())
    events = []

    async def emit(o):
        events.append(o)

    async def say(tb, text):
        await asyncio.sleep(0.01)
        tb.note_user_speech(text)

    def snap(j, lang="en"):
        st = j.state()
        return {"id": st["id"], "doc_id": st["doc_id"], "equipment": st["equipment"], "status": st["status"],
                "refusals": st["refusals"], "lang": lang,
                "done": [{"n": s["n"], "via": s["via"], "at": s["at"]} for s in st["steps"] if s["status"] == "done"]}

    corpus = json.loads((ROOT / "corpus.json").read_text())["chunks"]

    # ---------- C: clean display and speech, corpus untouched ----------
    all_steps = [s for d in jobs.DOCS.values() for s in jobs.Job(d).steps]
    check("C: no checklist step in any SOP or safety note shows a search-helper sentence",
          not [s["citation"] for s in all_steps if helper_in(s["text"])] and all(s["text"] for s in all_steps), f"{len(all_steps)} steps")
    check("C: no checklist step speaks a search-helper sentence", not [s["citation"] for s in all_steps if helper_in(s["spoken"])])
    seal = jobs.Job(jobs.DOCS["FV-SOP-03"], "P-103")
    check("C: seal job — 'This is the seal leak fix for P-103' gone from step 4, rest of the wording kept",
          seal.steps[3]["text"] == "Inspect seal faces: scoring or chipping means replace the mechanical seal, never re-face it on the floor.")
    check("C: step order and citations unchanged", [s["citation"] for s in seal.steps] == [f"FV-SOP-03 §{i}" for i in range(1, 8)])
    check("C: exact codes and values kept on screen (SEL-M45-CARB, 18 Nm)", "SEL-M45-CARB" in seal.steps[4]["text"] and "18 Nm" in seal.steps[4]["text"])
    check("C: the search corpus still carries its helper sentences (retrieval unchanged)",
          any("This is the seal leak fix for P-103." in c["text"] for c in corpus)
          and any("This is the seal leak fix for P-103." in c["text"] for c in jobs.CHUNKS.values()))
    check("C: LOTO gates unchanged", {d: [s["section"] for s in jobs.Job(jobs.DOCS[d]).steps if s["loto"]] for d in
          ("FV-SOP-02", "FV-SOP-03", "FV-SOP-04", "FV-SOP-08", "FV-SOP-10", "FV-SAF-01", "FV-SOP-01")} ==
          {"FV-SOP-02": ["§1"], "FV-SOP-03": ["§3"], "FV-SOP-04": ["§1"], "FV-SOP-08": ["§2"], "FV-SOP-10": ["§2"],
           "FV-SAF-01": ["§1"], "FV-SOP-01": []})

    # ---------- B: gate step known; Kore told once at job start ----------
    tb = LiveToolbox(agent, "local-tfidf", emit)
    r = await tb.start_job("seal replacement", "P-103")
    check("B: state names the LOTO gate step (3) so the card can label steps 1-2", events[-1]["job"]["gate_step"] == 3)
    check("B: Kore's job-start note: steps one to two inspection only, no contact; hands-on waits for LOTO at step three",
          "steps one to two are inspection only, no contact" in r["intro"] and "lockout-tagout at step three" in r["intro"], r["intro"])
    tbx = LiveToolbox(agent, "local-tfidf", emit)
    r2 = await tbx.start_job("lockout tagout", "P-105")
    check("B: no inspection phrase when the gate is step 1", "inspection only" not in r2["intro"])

    # ---------- A: resume after LOTO confirmed ----------
    for w in ("done", "done", "LOTO applied"):
        await say(tb, w)
        await tb.job_step("done")
    j = tb.job
    check("A setup: steps 1-3 confirmed incl. LOTO, at step 4", j.cur == 3 and j.loto == "voice")
    s1 = snap(j, "hi")
    tb2 = LiveToolbox(agent, "local-tfidf", emit)          # a new connection: the old toolbox is gone
    note = await tb2.resume_job(s1)
    j2 = tb2.job
    ev = events[-1]
    check("A: resumes at step 4 of 7 with steps 1-3 ticked, nothing else", j2 and j2.cur == 3
          and [s["status"] for s in j2.steps] == ["done"] * 3 + ["todo"] * 4 and ev["event"] == "resume")
    check("A: same job ID, LOTO stays confirmed", j2.id == j.id and j2.loto == "voice" and j2.steps[2]["via"] == "voice")
    check("A: note to Kore: back on the job, step 4 of 7, in Hindi, then the step", note.startswith("[Screen note, not spoken by the engineer")
          and "restored at step 4 of 7" in note and "In Hindi" in note and "Check the seal faces" in note, note[:160])
    r = await tb2.job_step("done")
    check("A: a 'done' said before the drop does not tick step 4", r["ok"] is False and j2.cur == 3)
    await say(tb2, "done")
    r = await tb2.job_step("done")
    check("A: after resume, 'done' ticks step 4 -> step 5", r["ok"] and r["step"] == 5)
    check("A: the idle watchdog holds for the resumed job", tb2.human_busy())

    # ---------- A: resume before LOTO -> gate still blocks ----------
    tb3 = LiveToolbox(agent, "local-tfidf", emit)
    await tb3.start_job("seal replacement", "P-104")
    for w in ("done", "done"):
        await say(tb3, w)
        await tb3.job_step("done")
    tb4 = LiveToolbox(agent, "local-tfidf", emit)
    await tb4.resume_job(snap(tb3.job))
    j4 = tb4.job
    check("A: dropped before LOTO -> resumes at step 3, gate not passed", j4.cur == 2 and j4.loto is None and j4.step["loto"])
    await say(tb4, "done")
    r = await tb4.job_step("done")
    check("A: the LOTO gate still blocks a plain 'done' after reconnect", r["ok"] is False and r.get("blocked_by_gate") and j4.cur == 2)
    check("A: the gate still blocks a Done tap without the LOTO tick", await tb4.ui_job("done") is None and j4.cur == 2)
    await say(tb4, "LOTO applied")
    r = await tb4.job_step("done")
    check("A: 'LOTO applied' then passes the gate", r["ok"] and r["step"] == 4 and j4.loto == "voice")

    # ---------- A: resume impossible -> refused, nothing guessed ----------
    base = snap(tb3.job)
    bad = {"gap in confirmed steps": {**base, "done": [{"n": 1, "via": "voice"}, {"n": 3, "via": "voice"}]},
           "unknown SOP": {**base, "doc_id": "FV-SOP-99"},
           "pump not covered": {**base, "equipment": "P-101"},
           "already finished": {**base, "done": [{"n": i, "via": "tap"} for i in range(1, 8)]},
           "bad id": {**base, "id": "x"}, "nothing sent": None}
    refused = []
    for name, sn in bad.items():
        tbb = LiveToolbox(agent, "local-tfidf", emit)
        n = await tbb.resume_job(sn)
        if n is None and tbb.job is None and events[-1]["event"] == "resume_failed":
            refused.append(name)
    check("A: inconsistent or impossible records are refused (page logs the job as not finished)", refused == list(bad), refused)
    tbp = LiveToolbox(agent, "local-tfidf", emit)
    note = await tbp.resume_job({**base, "status": "paused"})
    check("A: a paused job resumes paused", tbp.job.status == "paused" and "paused at step 3" in note)

    # ---------- job IDs are never reused after a resume ----------
    tbi = LiveToolbox(agent, "local-tfidf", emit)
    await tbi.resume_job({**base, "id": "JOB-090"})
    tbn = LiveToolbox(agent, "local-tfidf", emit)
    await tbn.start_job("coupling alignment", "P-101")
    check("A: a later new job gets a number above the resumed one", int(tbn.job.id[4:]) > 90, tbn.job.id)

    # ---------- bridge routes job_resume and sends Kore the note ----------
    sess, ws = FakeSession(), FakeWS()
    live._client = FakeClient(FakeConnect(sess))
    bridge = live.LiveBridge(ws, agent, "local-tfidf")
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.05)
    ws.push_json({"type": "job_resume", "job": s1})
    await asyncio.sleep(0.1)
    check("A: bridge: job_resume rebuilds the job and Kore gets the resume note",
          bridge.toolbox.job and bridge.toolbox.job.cur == 3
          and any("restored at step 4 of 7" in (k.get("text") or "") for k in sess.realtime)
          and any(m.get("type") == "job" and m.get("event") == "resume" for m in ws.out_json))
    ws.push_json({"type": "end"})
    await asyncio.wait_for(task, 5)

    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
