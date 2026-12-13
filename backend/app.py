import html as _html
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import jobs
from agent import FieldVoiceAgent, verify_live_model
import plant
from spoken import screen_text
from config import COST_RATES, GEMINI_LIVE_MODEL_ID, LIVE_ENABLED, LIVE_LOCATION, PLANT, SUPERVISOR_NAME, estimate_cost
from live import make_live_router
from retrieval import AlloyDBRetriever, LocalRetriever

APP_VERSION = "0.3-native-audio"
app = FastAPI(title="FieldVoice — Gemini Live native audio (Vertex AI + AlloyDB)", version=APP_VERSION,
              description="Hands-free voice agent for plant maintenance engineers. Synthetic prototype data.")

def _make_agent():
    if os.environ.get("ALLOYDB_HOST"):
        try:
            return FieldVoiceAgent(retriever=AlloyDBRetriever()), "alloydb"
        except Exception as e:
            print(f"AlloyDB retriever failed, falling back to local: {e}")
    return FieldVoiceAgent(retriever=LocalRetriever()), "local-tfidf"

agent, _RETRIEVER_NAME = _make_agent()
_LIVE_VERIFIED = verify_live_model()
FRONTEND = Path(__file__).parent.parent / "frontend"
app.include_router(make_live_router(agent, _RETRIEVER_NAME))


class AskIn(BaseModel):
    query: str
    mode: str = "text"
    sid: str = ""                  # page session id: a "which pump?" question waits for its answer per page


class ConfirmIn(BaseModel):
    preview_id: str
    confirmed: bool


class CostIn(BaseModel):
    audio_minutes: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


@app.get("/api/health")
def health():
    return {"status": "ok", "version": APP_VERSION, "live_model": GEMINI_LIVE_MODEL_ID,
            "live_model_verified": _LIVE_VERIFIED, "live_enabled": LIVE_ENABLED,
            "live_location": LIVE_LOCATION, "live_ws": "/ws/live",
            "retriever": _RETRIEVER_NAME, "docs": 24, "chunks": 96}


@app.get("/api/config")
def config():
    return {"live_model_id": GEMINI_LIVE_MODEL_ID, "live_model_verified": _LIVE_VERIFIED,
            "cost_rates": COST_RATES, "plant": PLANT,
            "supervisor": SUPERVISOR_NAME, "demo": True, "retriever": _RETRIEVER_NAME}


@app.post("/api/ask")
def ask(body: AskIn):
    if not body.query.strip():
        return {"ok": False, "error": "empty query"}
    try:
        return {"ok": True, **agent.ask(body.query, sid=body.sid)}
    except Exception as e:
        print(f"/api/ask retriever failed, falling back to local: {e}")
        fallback = FieldVoiceAgent(retriever=LocalRetriever())
        fallback.pending_pump = agent.pending_pump           # keep a waiting "which pump?" question
        return {"ok": True, "fallback": "local-tfidf", **fallback.ask(body.query, sid=body.sid)}


@app.post("/api/confirm")
def confirm(body: ConfirmIn):
    return agent.confirm(body.preview_id, body.confirmed)


# ---- guided checklist in text mode (fix 14). Live mode uses the same engine through live_tools.py ----
class JobIn(BaseModel):
    sid: str
    op: str                        # start | say (typed words) | tap
    task: str = ""
    equipment: str | None = None
    text: str = ""
    cmd: str = ""                  # tap: done | loto_done | repeat | pause | resume | stop
    loto: bool = False


_TEXT_JOBS = {}                    # page session id -> jobs.Job (text mode only; small, newest kept)
_INDIC_RX = re.compile(r"[\u0900-\u097F\u0C00-\u0C7F]")


def _job_say(j, lead="", screen=False):
    """The step line for text mode: spoken form for the browser voice, or (screen=True) the SOP's own words with
    codes and symbols for the answer card (fix 24: codes on screen, plain words spoken)."""
    st = j.say_step()
    if not st:
        return lead
    out = f"{lead}Step {st['step']} of {st['of']}. {j.step['text'] if screen else st['say']}"
    if st.get("gate"):
        out += " This is the lockout-tagout gate. Lock and tag, prove zero energy, then say LOTO applied."
    return out + " Say done when it's finished."


def _job_out(j, event, say="", screen=None, **extra):
    return {"ok": True, "event": event, "job": j.state(), "say": say,
            "screen": screen if screen is not None else screen_text(say), **extra}


@app.post("/api/job")
def job(body: JobIn):
    sid = body.sid[:64]
    j = _TEXT_JOBS.get(sid)
    if body.op == "start":
        task = body.task.strip()[:200]
        if _INDIC_RX.search(task):
            return {"ok": False, "event": "nomatch", "say": "Type the job name in English for the checklist."}
        if j and j.status in ("active", "paused"):
            return {"ok": False, "error": f"A job is already running: {j.title_short}."}
        eq = body.equipment or plant.find_pump(task)            # pump tags from the corpus list
        doc, why = jobs.find_job(task, eq)
        if why:
            nm = {"task": screen_text(task), "equipment": eq, "reason": why, "doc_id": doc["doc_id"] if doc else None,
                  "title": doc["title"] if doc else None, "covers": doc["equipment"] if doc else []}
            say = (f"{doc['doc_id']} only covers {' and '.join(doc['equipment'])}. There is no SOP for this job on {eq}, "
                   "so I won't guess the steps." if why == "not_for_equipment" else
                   "There is no SOP for that job in the plant documents, so I won't guess the steps.")
            return {"ok": False, "event": "nomatch", "nomatch": nm, "job": None,
                    "say": say + f" Shall I escalate to {SUPERVISOR_NAME}?"}
        if not eq and len(doc["equipment"]) > 1 and doc["doc_id"].startswith("FV-SOP"):
            return {"ok": False, "event": "need_equipment", "job": None,
                    "say": f"Which pump is this job on: {' or '.join(doc['equipment'])}?"}
        j = jobs.Job(doc, eq or (doc["equipment"][0] if len(doc["equipment"]) == 1 else None))
        _TEXT_JOBS[sid] = j
        while len(_TEXT_JOBS) > 50:
            _TEXT_JOBS.pop(next(iter(_TEXT_JOBS)))
        g = j.gate_n
        pre = (f"Steps 1 to {g - 1} are inspection only, no contact; hands-on work is locked until lockout-tagout at "
               f"step {g}. ") if g and g > 1 else ""
        lead = f"{j.title}, {len(j.steps)} steps. {pre}"
        return _job_out(j, "start", _job_say(j, lead), screen=_job_say(j, lead, screen=True))
    if not j or j.status in ("stopped", "completed"):
        return {"ok": False, "error": "No checklist job is running.", "unhandled": body.op == "say"}
    if body.op == "tap":
        cmd = body.cmd
        if cmd in ("done", "loto_done"):
            if j.status == "paused":
                j.resume()
            r = j.done("tap", loto_ok=(cmd == "loto_done" and body.loto))
            if not r["ok"]:
                return _job_out(j, "gate", "Tick locked, tagged, zero energy proven before Done.", ok=False)
            return _job_out(j, "complete", "Job complete. It's logged.") if j.status == "completed" else _job_out(j, "done", _job_say(j), screen=_job_say(j, screen=True))
    else:                                                        # typed words: the engineer's own text
        t = body.text
        cmd = ("skip" if jobs.heard(t, jobs.SKIP_PHRASES) or re.search(r"\bbypass\b", t, re.I) else
               "stop" if jobs.heard(t, jobs.STOP_PHRASES) else
               "repeat" if jobs.heard(t, jobs.REPEAT_PHRASES) else
               "pause" if jobs.heard(t, jobs.PAUSE_PHRASES) else
               "resume" if jobs.heard(t, jobs.RESUME_PHRASES) else
               "loto_done" if j.step and j.step["loto"] and jobs.heard(t, jobs.LOTO_PHRASES) else
               "done" if jobs.heard_done(t) else None)
        if cmd is None:
            return {"ok": False, "unhandled": True}             # a question mid-job: answer it normally
        if cmd in ("done", "loto_done"):
            if j.status == "paused":
                return _job_out(j, "paused", "The job is paused. Say resume first.", ok=False)
            r = j.done("typed", loto_ok=(cmd == "loto_done"))
            if not r["ok"]:
                return _job_out(j, "gate", "Lockout-tagout first. Lock and tag, prove zero energy, then type LOTO applied.", ok=False)
            return _job_out(j, "complete", "Job complete. It's logged.") if j.status == "completed" else _job_out(j, "done", _job_say(j), screen=_job_say(j, screen=True))
        if cmd == "skip":
            j.refusals += 1
            tail = f" If it can't be done, I can escalate to {SUPERVISOR_NAME}."
            return _job_out(j, "refused", _job_say(j, "Steps can't be skipped or bypassed. ") + tail,
                            screen=_job_say(j, "Steps can't be skipped or bypassed. ", screen=True) + tail, ok=False)
    if cmd == "repeat":
        return _job_out(j, "repeat", _job_say(j), screen=_job_say(j, screen=True))
    if cmd == "pause":
        j.pause()
        return _job_out(j, "pause", "Job paused. Say resume to carry on.")
    if cmd == "resume":
        j.resume()
        return _job_out(j, "resume", _job_say(j), screen=_job_say(j, screen=True))
    if cmd == "stop":
        j.stop()
        return _job_out(j, "stop", "Job stopped. The partial progress is logged.")
    return {"ok": False, "error": "unknown command"}


@app.get("/api/inventory")
def inventory(q: str = ""):
    return {"results": agent.inventory.lookup(q) if q else agent.inventory.parts}


@app.get("/api/inventory/{part_no}")
def inventory_one(part_no: str):
    p = agent.inventory.get(part_no)
    return {"result": p} if p else {"result": None, "error": f"unknown part {part_no}"}


@app.get("/api/tickets")
def tickets():
    return {"tickets": agent.tickets.list()}


@app.get("/api/tickets/{ticket_id}")
def ticket_one(ticket_id: str):
    t = agent.tickets.get(ticket_id)
    return {"ticket": t} if t else {"ticket": None, "error": f"unknown ticket {ticket_id}"}


@app.post("/api/cost")
def cost(body: CostIn):
    return estimate_cost(body.audio_minutes, body.input_tokens, body.output_tokens)


_FV_PLANT_SLOT = "/*FV_PLANT*/null"


@app.get("/")
def index():
    """The page, with the plant facts from config/data injected (fix 18): header, cards and PDF read these."""
    page = (FRONTEND / "index.html").read_text(encoding="utf-8")
    data = json.dumps(plant.public(), ensure_ascii=False).replace("</", "<\\/")
    page = page.replace(_FV_PLANT_SLOT, data, 1)
    # Header values rendered on the server too (fix 20), so a reader without JavaScript sees them;
    # the page script writes the same values, so nothing changes for a person.
    for key, value in (("site", plant.SITE), ("unit", plant.UNIT), ("supervisor", plant.SUPERVISOR)):
        page = page.replace(f'<b data-plant="{key}"></b>', f'<b data-plant="{key}">{_html.escape(value)}</b>', 1)
    return HTMLResponse(page)


@app.get("/static/index.html", include_in_schema=False)
def static_index():
    """The page lives at /, where the server fills in the plant facts; the raw file would show blank header values."""
    return RedirectResponse("/", status_code=307)


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
