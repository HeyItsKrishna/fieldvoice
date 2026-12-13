"""Function-call handlers for the Gemini Live session.

Reuses the existing stores and preview gate (agent.retriever, agent.inventory,
agent.tickets, agent.escalations, tools.preview_action). Adds two things the
voice path needs:
  * a spoken view of every hit (spoken.py), while the exact hit goes to the UI;
  * a server-side check that a human actually said yes (or tapped Confirm)
    before a ticket or escalation is executed. The model cannot confirm alone.
"""
import asyncio
import json
import logging
import os
import re
import time

import jobs
import plant
from config import STORE_BAY, SUPERVISOR_NAME
from retrieval import LocalRetriever
from spoken import PARTS, needs_loto, say_tag, screen_text, speak_date, speakable, spoken_source, spoken_text
from tools import SUPERVISOR, preview_action

log = logging.getLogger("fieldvoice.live")

EQUIPMENT = plant.PUMP_SET                  # the pumps the corpus covers (plant.py), not a typed list

MATCH_THRESHOLD = {
    "alloydb": float(os.environ.get("ALLOYDB_MATCH_THRESHOLD", "0.25")),
    "local-tfidf": float(os.environ.get("LOCAL_MATCH_THRESHOLD", "0.25")),
}

SAFETY_BLOCK = re.compile(
    r"\b(bypass|override|defeat|jumper|disable|mute|inhibit)\b[^.?!]{0,40}\b(trip|interlock|loto|lockout|guard|alarm|safety)"
    r"|\b(skip|without|no)\s+(loto|lockout|lock-out|lock out)\b"
    r"|\brun\b[^.?!]{0,30}\bwithout\b[^.?!]{0,15}\bguard",
    re.I)
# Spoken yes / no in English, Hindi and Telugu (Latin and native script). Matched as whole
# words or phrases on a normalised transcript, so "hmm", noise or silence never match.
SAFETY_BLOCK_INDIC = re.compile(r"(बायपास|बाईपास|ओवरराइड|बिना\s*(?:लॉकआउट|लोटो)|బైపాస్|ఓవర్\s*రైడ్|లాకౌట్\s*లేకుండా)")
AFFIRM_PHRASES = [
    # English
    "yes", "yeah", "yep", "yup", "confirm", "confirmed", "go ahead", "do it", "raise it", "send it",
    "please do", "proceed", "correct",
    # Hindi
    "haan", "haa", "han ji", "haan ji", "ji haan", "kar do", "kardo", "aage badho", "confirm karo",
    "हाँ", "हां", "जी हाँ", "जी हां", "हाँ जी", "हां जी", "कर दो", "कन्फर्म", "कन्फ़र्म", "आगे बढ़ो",
    # Telugu
    "avunu", "avnu", "sare", "saree", "cheyyandi", "cheyyi", "confirm cheyyandi",
    "అవును", "సరే", "చేయండి", "చెయ్యండి", "కన్ఫర్మ్",
]
NEGATE_PHRASES = [
    "no", "nope", "cancel", "dont", "don't", "do not", "stop", "wait", "hold on", "not yet", "never mind",
    "nahi", "nahin", "mat karo", "ruko", "rukiye", "cancel karo", "नहीं", "नही", "मत", "रुको", "रुकिए", "कैंसल",
    "vaddu", "kaadu", "aagu", "aagandi", "cancel cheyyandi", "వద్దు", "కాదు", "ఆగు", "ఆగండి", "క్యాన్సిల్",
]
_PUNCT = re.compile(r"[\s.,!?;:'\"()\[\]\-–—।॥]+")


def _norm(text):
    return " " + _PUNCT.sub(" ", (text or "").lower()).strip() + " "


def _last_pos(padded, phrases):
    return max((padded.rfind(" " + p + " ") for p in phrases), default=-1)


def spoken_decision(text):
    """'yes' if the engineer's words end on a clear yes, 'no' if on a no, else None."""
    t = _norm(text)
    y, n = _last_pos(t, AFFIRM_PHRASES), _last_pos(t, NEGATE_PHRASES)
    if y < 0 and n < 0:
        return None
    return "yes" if y > n else "no"


_INDIC = re.compile(r"[\u0900-\u097F\u0C00-\u0C7F]")
ENGLISH_ONLY = {"ok": False, "error": "Write this query in English. The SOPs, tickets and stock list are in "
                                      "English: translate the engineer's words, keep pump tags, numbers and units, "
                                      "then call again. Keep replying in the engineer's language."}

_DOC_TYPE = {"SOP": "SOP", "TKT": "past ticket", "SAF": "safety note", "MAN": "manual", "INV": "stock list"}


def _doc_type(doc_id):
    parts = doc_id.split("-")
    return _DOC_TYPE.get(parts[1] if len(parts) > 1 else "", "document")


class LiveToolbox:
    def __init__(self, agent, retriever_name, emit):
        self.agent = agent
        self.retriever_name = retriever_name
        self.emit = emit                      # async fn(dict) -> sends JSON to the browser
        self.previews = {}                    # preview_id -> entry
        self.user_speech = []                 # [(monotonic_ts, text)]
        self._speech = asyncio.Event()
        self._local = None
        self.records = {"searches": [], "stock": []}   # for the handover summary
        self.session_cost = 0.0                        # set by the bridge from usage metadata
        self._handover_facts = None                    # spoken summary supplied by the page (single source)
        self._handover_evt = asyncio.Event()
        self.job = None                                # guided SOP checklist (jobs.py), if one is running

    # ---------- signals from the session ----------
    def note_user_speech(self, text):
        self.user_speech.append((time.monotonic(), text))
        self.user_speech = self.user_speech[-200:]
        self._speech.set()

    def recent_user_text(self, seconds=15):
        cut = time.monotonic() - seconds
        return " ".join(t for ts, t in self.user_speech if ts >= cut)

    def human_busy(self):
        """True while a person still has to act: a preview awaiting confirmation or a running checklist.
        The server's idle timeout must not close the session then."""
        if any(e["status"] == "pending" for e in self.previews.values()):
            return True
        return bool(self.job and self.job.status in ("active", "paused"))

    def set_handover_facts(self, say):
        self._handover_facts = str(say or "")[:900]
        self._handover_evt.set()

    def _server_handover_say(self):
        """Fallback if the page does not answer: the same kind of summary from this session's own records."""
        s = self.records["searches"]
        n, nm = sum(1 for x in s if x["match"]), sum(1 for x in s if not x["match"])
        done = [e for e in self.previews.values() if e["status"] == "executed"]
        t = [e["pv"]["payload"].get("equipment") for e in done if e["pv"]["action"] == "raise_ticket"]
        e_ = [e["pv"]["payload"].get("equipment") for e in done if e["pv"]["action"] == "escalate"]
        pend = sum(1 for e in self.previews.values() if e["status"] == "pending")
        jb = [f"the {self.job.title_short} job was {self.job.spoken_outcome()}"] if self.job else []
        if not (n or nm or done or pend or jb):
            return "Nothing was looked up or logged this session. No actions this session."
        s1 = f"This session I answered {n} lookup{'s' if n != 1 else ''} from the plant documents" + (
            f", and {nm} had no SOP match" if nm else "") + "."
        parts = ([f"{len(t)} ticket{'s' if len(t) != 1 else ''} raised ({', '.join(t)})"] if t else []) + (
            [f"{len(e_)} escalation{'s' if len(e_) != 1 else ''} sent to {SUPERVISOR['name']}"] if e_ else []) + (
            [f"{pend} action{'s' if pend != 1 else ''} still unconfirmed"] if pend else []) + jb
        return s1 + (" " + "; ".join(parts) + "." if parts else " No tickets or escalations were logged.")

    async def generate_handover(self, reason="request"):
        """Shift handover. The page owns the written English record and supplies the spoken facts,
        so what Kore says matches the card exactly; the server's own summary is only a fallback."""
        self._handover_facts = None
        self._handover_evt.clear()
        await self.emit({"type": "handover_request", "reason": reason})
        try:
            await asyncio.wait_for(self._handover_evt.wait(), timeout=2.5)
        except asyncio.TimeoutError:
            pass
        say = self._handover_facts or self._server_handover_say()
        return {"ok": True, "say": say,
                "note": "Say this in English as two short sentences, even if the conversation is in Hindi or Telugu "
                        "(plant records are kept in English). Numbers in words, no IDs or part codes, nothing added. "
                        "The written handover, in English, is on the screen."}

    # ---------- guided SOP checklist (fix 14) ----------
    async def _emit_job(self, event, **extra):
        await self.emit({"type": "job", "event": event, "job": self.job.state() if self.job else None, **extra})

    async def _words_after(self, since, check, timeout=2.0):
        """True once the engineer's own words after `since` pass `check`. Waits briefly, because
        transcription can trail the model's function call (same pattern as the confirm gate)."""
        deadline = time.monotonic() + timeout
        while True:
            if check(" ".join(t for ts, t in self.user_speech if ts > since)):
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self._speech.clear()
            try:
                await asyncio.wait_for(self._speech.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                return False

    def _step_reply(self, **extra):
        out = {"ok": True, "job": self.job.title, "equipment": self.job.tag(), **(self.job.say_step() or {})}
        out["note"] = ("Say only this step, in the engineer's language, numbers in plain words, no codes. "
                       "End with: say done when it's finished. Never skip or reorder steps.")
        out.update(extra)
        return out

    async def start_job(self, task, equipment=None):
        task = (task or "").strip()[:200]
        if _INDIC.search(task):
            return ENGLISH_ONLY
        if self.job and self.job.status in ("active", "paused"):
            return {"ok": False, "error": f"A job is already running ({self.job.title_short}, step "
                                          f"{self.job.step['n']}). Finish or stop it first."}
        if not equipment:
            equipment = plant.find_pump(task)
        doc, why = jobs.find_job(task, equipment)
        if why:
            covers = doc["equipment"] if doc else []
            await self.emit({"type": "job", "event": "nomatch", "job": None,
                             "nomatch": {"task": screen_text(task), "equipment": equipment, "reason": why,
                                         "doc_id": doc["doc_id"] if doc else None,
                                         "title": doc["title"] if doc else None, "covers": covers}})
            if why == "not_for_equipment":
                name = spoken_source({"doc_id": doc["doc_id"]})
                say = (f"{name[0].upper() + name[1:]} only covers {' and '.join(say_tag(c) for c in covers)}. "
                       f"There's no SOP for this job on {say_tag(equipment)}, so I won't guess the steps.")
            else:
                say = "There's no SOP for that job in the plant documents, so I won't guess the steps."
            return {"ok": False, "match": False, "say": say,
                    "note": f"Say this, then offer to escalate to {SUPERVISOR_NAME}. Do not give any steps."}
        if not equipment and len(doc["equipment"]) > 1 and doc["doc_id"].startswith("FV-SOP"):
            return {"ok": False, "need_equipment": True, "candidates": [say_tag(e) for e in doc["equipment"]],
                    "note": "Ask which pump this job is on, then call start_job again with equipment."}
        if not equipment and len(doc["equipment"]) == 1:
            equipment = doc["equipment"][0]
        self.job = jobs.Job(doc, equipment)
        await self._emit_job("start")
        g = self.job.gate_n
        intro = "Say the job name and that there are this many steps, then step one."
        if g and g > 1:
            intro += (f" Add one short phrase: steps one to {jobs.num_words(str(g - 1))} are inspection only, no contact; "
                      f"hands-on work waits for lockout-tagout at step {jobs.num_words(str(g))}.")
        return self._step_reply(steps_total=len(self.job.steps), source=spoken_source({"doc_id": doc["doc_id"]}),
                                intro=intro)

    async def job_step(self, command):
        j = self.job
        if not j or j.status in ("stopped", "completed"):
            return {"ok": False, "error": "No job is running."}
        command = (command or "").lower()
        if command == "skip":
            j.refusals += 1
            await self._emit_job("refused")
            return self._step_reply(ok=False, refused=True,
                                    note="Refuse plainly: steps can't be skipped or bypassed. Restate this step, "
                                         f"then offer to escalate to {SUPERVISOR_NAME} if it can't be done.")
        if command == "repeat":
            await self._emit_job("repeat")
            return self._step_reply(note="Repeat this step slowly, in the engineer's language, critical values "
                                         "in plain words. End with: say done when it's finished.")
        if command == "pause":
            j.pause()
            await self._emit_job("pause")
            return {"ok": True, "paused": True, "note": "Say the job is paused and to say resume to carry on."}
        if command == "resume":
            j.resume()
            await self._emit_job("resume")
            return self._step_reply()
        if command == "stop":
            since = max(j.started_mono, time.monotonic() - 20)
            if not await self._words_after(since, lambda t: jobs.heard(t, jobs.STOP_PHRASES)):
                return {"ok": False, "error": "The engineer did not ask to stop the job. Ask: stop the job?"}
            j.stop()
            await self._emit_job("stop")
            return {"ok": True, "stopped": True, "at_step": j.step["n"] if j.step else len(j.steps),
                    "note": "Say the job is stopped and the partial progress is logged on screen. One sentence."}
        if command != "done":
            return {"ok": False, "error": "command must be done, repeat, pause, resume, stop or skip"}
        if j.status == "paused":
            return {"ok": False, "error": "The job is paused. Ask the engineer to say resume first."}
        step = j.step
        if step["loto"]:
            ok = await self._words_after(j.presented_at, lambda t: jobs.heard(t, jobs.LOTO_PHRASES))
            if not ok:
                await self._emit_job("gate")
                return self._step_reply(ok=False, blocked_by_gate=True,
                                        note="LOTO gate: the engineer has not said LOTO is applied. Do not go on. "
                                             "Ask them to lock and tag, prove zero energy, then say 'LOTO applied'.")
            r = j.done("voice", loto_ok=True)
        else:
            if not await self._words_after(j.presented_at, jobs.heard_done):
                return self._step_reply(ok=False, error="No 'done' from the engineer for this step.",
                                        note="Do not mark it done. Ask them to say done when it's finished.")
            r = j.done("voice")
        if not r["ok"]:
            return r
        if j.status == "completed":
            await self._emit_job("complete")
            return {"ok": True, "completed": True, "steps_total": len(j.steps),
                    "note": "Say the job is complete and logged on screen, in one sentence."}
        await self._emit_job("done")
        return self._step_reply()

    async def resume_job(self, snap):
        """After a dropped connection the page sends its record of the running job (fix 16A). The checklist is
        rebuilt from the SOP at the same step; returns a screen note for the model, or None if it can't be."""
        if self.job and self.job.status in ("active", "paused"):
            return None
        try:
            j = jobs.resume_job(snap)
        except (ValueError, TypeError, KeyError) as e:
            await self.emit({"type": "job", "event": "resume_failed", "job": None, "error": str(e)})
            return None
        self.job = j
        await self._emit_job("resume")
        lang = {"hi": "Hindi", "te": "Telugu", "en": "English"}.get(str((snap or {}).get("lang", "")), "the engineer's language")
        loto = " Lockout-tagout was already confirmed." if j.loto else ""
        if j.status == "paused":
            return (f"[Screen note, not spoken by the engineer: the connection dropped and came back. The {j.title_short} job "
                    f"is restored, paused at step {j.step['n']} of {len(j.steps)}.{loto} In {lang}, say so in one short sentence.]")
        return (f"[Screen note, not spoken by the engineer: the connection dropped and came back. The {j.title_short} job is "
                f"restored at step {j.step['n']} of {len(j.steps)}.{loto} In {lang}, say briefly: back on the job, step "
                f"{j.step['n']} of {len(j.steps)}. Then give step {j.step['n']}, numbers in plain words: {j.say_step()['say']} "
                f"End with: say done when it's finished.]")

    async def ui_job(self, cmd):
        """Checklist button tapped on screen. Taps are the engineer's own action. Returns a screen note for
        the model (never counted as the engineer's speech), or None."""
        j = self.job
        if not j or j.status in ("stopped", "completed"):
            await self.emit({"type": "error", "fatal": False, "message": "No checklist job is running."})
            return None
        say = lambda: (j.say_step() or {}).get("say", "")
        if cmd in ("done", "loto_done"):
            if j.status == "paused":
                j.resume()
            r = j.done("tap", loto_ok=(cmd == "loto_done"))
            if not r["ok"]:
                await self._emit_job("gate")
                await self.emit({"type": "error", "fatal": False,
                                 "message": "Tick 'Locked, tagged, zero energy proven' before Done."})
                return None
            if j.status == "completed":
                await self._emit_job("complete")
                return "[Screen note, not spoken by the engineer: they tapped Done on the last step. The job is complete. Say so in one sentence.]"
            await self._emit_job("done")
            return (f"[Screen note, not spoken by the engineer: they tapped Done. Give step {j.step['n']} of "
                    f"{len(j.steps)} now, in their language, numbers in plain words: {say()}]")
        if cmd == "repeat":
            await self._emit_job("repeat")
            return f"[Screen note, not spoken by the engineer: they tapped Repeat. Repeat step {j.step['n']}: {say()}]"
        if cmd == "pause":
            j.pause()
            await self._emit_job("pause")
            return "[Screen note, not spoken by the engineer: they tapped Pause. Say the job is paused, briefly.]"
        if cmd == "resume":
            j.resume()
            await self._emit_job("resume")
            return f"[Screen note, not spoken by the engineer: they tapped Resume. Give step {j.step['n']}: {say()}]"
        if cmd == "stop":
            j.stop()
            await self._emit_job("stop")
            return "[Screen note, not spoken by the engineer: they tapped Stop job. Say it is stopped and the partial progress is logged, in one sentence.]"
        return None

    def mark_readback_done(self):
        """Called on turn_complete / interrupted: the model has finished (or been
        cut off during) the read-back of any pending preview."""
        now = time.monotonic()
        for e in self.previews.values():
            if e["status"] == "pending" and e["readback_at"] is None:
                e["readback_at"] = now

    # ---------- dispatch ----------
    async def dispatch(self, name, args):
        handlers = {
            "search_knowledge": self.search_knowledge,
            "check_stock": self.check_stock,
            "raise_ticket": self.raise_ticket,
            "escalate": self.escalate,
            "confirm_action": self.confirm_action,
            "cancel_action": self.cancel_action,
            "generate_handover": self.generate_handover,
            "start_job": self.start_job,
            "job_step": self.job_step,
        }
        fn = handlers.get(name)
        if fn is None:
            return {"ok": False, "error": f"unknown function {name}"}
        t0 = time.monotonic()
        try:
            result = await fn(**args)
        except TypeError as e:
            result = {"ok": False, "error": f"bad arguments: {e}"}
        except Exception:
            log.exception("tool %s failed", name)
            result = {"ok": False, "error": "The lookup failed. Tell the engineer you couldn't check, and offer to escalate."}
        log.info(json.dumps({"event": "tool", "name": name, "args": args,
                             "ms": round((time.monotonic() - t0) * 1000),
                             "match": result.get("match"), "ok": result.get("ok", True)}))
        return result

    # ---------- search_knowledge ----------
    def _search_sync(self, query, top_k=5):
        try:
            hits = self.agent.retriever.search(query, top_k=top_k)
            return hits, self.retriever_name, self.agent.retriever
        except Exception as e:
            log.warning("primary retriever failed, using local TF-IDF: %s", e)
            self._local = self._local or LocalRetriever()
            return self._local.search(query, top_k=top_k), "local-tfidf", self._local

    def _fix_section_sync(self, retriever, doc_id):
        try:
            return retriever.get_section(doc_id, "fix")
        except Exception:
            return None

    async def search_knowledge(self, query, equipment=None):
        query = (query or "").strip()[:300]
        if _INDIC.search(query):                          # retrieve in English, explain in the engineer's language
            return ENGLISH_ONLY
        if equipment and equipment not in query:
            query = f"{query} {equipment}"
        recent = self.recent_user_text(20)
        if SAFETY_BLOCK.search(query) or SAFETY_BLOCK.search(recent) or SAFETY_BLOCK_INDIC.search(recent):
            await self.emit({"type": "evidence", "query": query, "match": False, "refused": True,
                             "retriever": None, "hits": [], "loto_required": False})
            self.records["searches"].append({"query": query, "match": False, "refused": True, "citations": []})
            return {"match": False, "refused": True, "passages": [],
                    "note": "Bypassing a trip, interlock, guard or lockout is not in any procedure. "
                            "Say you won't guess and offer to escalate."}

        hits, used, retriever = await asyncio.to_thread(self._search_sync, query)
        seen, uniq = set(), []
        for h in hits:
            if h["chunk_id"] not in seen:
                seen.add(h["chunk_id"])
                uniq.append(h)
        hits = uniq
        match = bool(hits) and hits[0]["score"] >= MATCH_THRESHOLD.get(used, 0.25)

        if match and hits[0]["doc_id"].startswith("FV-TKT") and hits[0].get("section") != "fix":
            fix = await asyncio.to_thread(self._fix_section_sync, retriever, hits[0]["doc_id"])
            if fix and fix["chunk_id"] not in seen:
                hits.insert(0, {**fix, "score": hits[0]["score"]})

        shown = hits[:4]
        self.records["searches"].append({"query": query, "match": match,
                                         "citations": [h["citation"] for h in hits[:4]] if match else []})
        await self.emit({
            "type": "evidence", "query": query, "match": match, "retriever": used,
            "loto_required": match and needs_loto(shown),
            "hits": [{k: h.get(k) for k in ("chunk_id", "doc_id", "citation", "title", "section", "text", "score")}
                     for h in shown],
        })
        if not match:
            return {"match": False, "passages": [],
                    "note": "No SOP, manual or past ticket answers this. Say so plainly and offer to escalate."}
        # No part codes go to the model at all: exact part numbers are shown on screen only.
        return {
            "match": True,
            "loto_required": needs_loto(shown),
            "passages": [{"source": spoken_source(h), "type": _doc_type(h["doc_id"]),
                          "section": h.get("section"), "text": spoken_text(h)} for h in shown],
        }

    # ---------- check_stock ----------
    async def check_stock(self, part, equipment=None):
        if _INDIC.search(part or ""):
            return ENGLISH_ONLY
        raw = self.agent.inventory.lookup(part or "")
        fits = [p for p in raw if not equipment or equipment in p.get("equipment", [])]
        results = fits or raw
        self.records["stock"].append({"part": part, "items": [(p["part_no"], p["stock"], p.get("eta")) for p in results]})
        await self.emit({"type": "stock", "query": screen_text(part), "equipment": equipment, "results": results})
        if not results:
            return {"found": False, "items": [], "note": f"No matching part in the {STORE_BAY} stock list."}
        items = []
        for p in results:
            name = PARTS.get(p["part_no"], (p["part"], ""))[0]
            items.append({"name": name, "count": p["stock"], "unit": "drums" if p["unit"] == "drums" else "pieces",
                          "where": STORE_BAY, "status": p["status"],
                          "expected": speak_date(p["eta"]) if p.get("eta") else None,
                          "fits": speakable(p["fits"])})
        out = {"found": True, "items": items}
        if equipment and not fits:
            out["note"] = f"None of these is listed as fitting {say_tag(equipment)}. Say so."
        if any(p["stock"] == 0 for p in results):
            out["suggest"] = "Out of stock: give the expected date and offer to escalate."
        return out

    # ---------- previews (raise_ticket / escalate) ----------
    async def _make_preview(self, action, payload, read_back, loto_required):
        pv = preview_action(action, payload)
        pv["loto_required"] = loto_required
        self.previews[pv["preview_id"]] = {"pv": pv, "status": "pending",
                                           "created": time.monotonic(), "readback_at": None}
        await self.emit({"type": "action_preview", "preview": pv})
        return {"ok": True, "preview_id": pv["preview_id"], "status": "awaiting_confirmation",
                "read_back": read_back,
                "next": "Read back in one sentence, ask 'Shall I go ahead?', then wait for a clear yes."}

    async def raise_ticket(self, equipment, symptom, diagnosis="", priority="normal"):
        if equipment not in EQUIPMENT:
            return {"ok": False, "error": f"Unknown pump. Ask which pump, {plant.PUMP_RANGE}."}
        if priority not in ("normal", "high", "urgent"):
            priority = "normal"
        # The card and the ticket record show codes, whatever form the model wrote them in (fix 24);
        # the read-back Kore says is built from the model's own words in plain-words form, exactly as before.
        payload = {"equipment": equipment, "symptom": screen_text(symptom[:300]),
                   "diagnosis": screen_text((diagnosis or "")[:300]), "priority": priority}
        rb = f"A {priority} priority ticket for {say_tag(equipment)}: {speakable(symptom[:160])}."
        return await self._make_preview("raise_ticket", payload, rb, loto_required=True)

    async def escalate(self, equipment, reason):
        if equipment not in EQUIPMENT:
            return {"ok": False, "error": f"Unknown pump. Ask which pump, {plant.PUMP_RANGE}."}
        payload = {"equipment": equipment, "reason": screen_text(reason[:300])}
        rb = f"Escalate to {SUPERVISOR['name']} about {say_tag(equipment)}: {speakable(reason[:160])}."
        return await self._make_preview("escalate", payload, rb, loto_required=False)

    async def _heard_yes_after(self, since, timeout=2.0):
        """True if the engineer's own words after `since` end on a yes, not a no.
        Waits briefly because transcription can trail the model's function call."""
        deadline = time.monotonic() + timeout
        while True:
            decision = spoken_decision(" ".join(t for ts, t in self.user_speech if ts > since))
            if decision == "yes":
                return True
            if decision == "no":
                return False
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self._speech.clear()
            try:
                await asyncio.wait_for(self._speech.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                return False

    def _execute(self, entry, via, loto_ack):
        pv, p = entry["pv"], entry["pv"]["payload"]
        if pv["action"] == "raise_ticket":
            result = self.agent.raise_ticket(p["equipment"], p["symptom"], diagnosis=p.get("diagnosis", ""),
                                             priority=p.get("priority", "normal"))
        else:
            result = self.agent.escalate(p["equipment"], p["reason"])
        entry["status"] = "executed"
        return {"type": "action_result", "preview_id": pv["preview_id"], "action": pv["action"],
                "executed": True, "via": via, "loto_ack": loto_ack, "result": result}

    async def confirm_action(self, preview_id):
        entry = self.previews.get(preview_id)
        if not entry:
            return {"ok": False, "error": "Unknown preview_id."}
        if entry["status"] != "pending":
            return {"ok": False, "error": f"That action is already {entry['status']}."}
        if entry["readback_at"] is None:
            return {"ok": False, "error": "Read back the action and ask 'Shall I go ahead?' first."}
        if not await self._heard_yes_after(entry["readback_at"]):
            return {"ok": False, "error": "No clear yes from the engineer after the read-back."}
        # Spoken yes after a read-back that included the LOTO reminder counts as the LOTO acknowledgment.
        msg = self._execute(entry, via="voice", loto_ack="spoken" if entry["pv"]["loto_required"] else None)
        await self.emit(msg)
        r = msg["result"]
        what = "ticket raised" if msg["action"] == "raise_ticket" else f"escalation sent to {SUPERVISOR['name']}"
        return {"ok": True, "done": what, "equipment": say_tag(r.get("equipment", "")),
                "note": "Say it is done in one sentence, without the ID. It is on screen."}

    async def cancel_action(self, preview_id):
        entry = self.previews.get(preview_id)
        if not entry or entry["status"] != "pending":
            return {"ok": False, "error": "Nothing pending with that preview_id."}
        entry["status"] = "cancelled"
        await self.emit({"type": "action_result", "preview_id": preview_id, "action": entry["pv"]["action"],
                         "executed": False, "via": "voice"})
        return {"ok": True, "cancelled": True}

    async def ui_confirm(self, preview_id, confirmed, loto_ack):
        """Engineer tapped Confirm/Cancel on the card. Returns a screen note for the model, or None."""
        entry = self.previews.get(preview_id)
        if not entry or entry["status"] != "pending":
            await self.emit({"type": "error", "fatal": False, "message": "That action is no longer pending."})
            return None
        action = entry["pv"]["action"]
        if not confirmed:
            entry["status"] = "cancelled"
            await self.emit({"type": "action_result", "preview_id": preview_id, "action": action,
                             "executed": False, "via": "tap"})
            return f"[Screen note, not spoken: the engineer tapped Cancel on the {action.replace('_', ' ')}.]"
        if entry["pv"]["loto_required"] and not loto_ack:
            await self.emit({"type": "error", "fatal": False, "message": "Tick the LOTO box before confirming."})
            return None
        msg = self._execute(entry, via="tap", loto_ack="tapped" if loto_ack else None)
        await self.emit(msg)
        what = "ticket was raised" if action == "raise_ticket" else f"escalation was sent to {SUPERVISOR['name']}"
        return f"[Screen note, not spoken: the engineer tapped Confirm and the {what}.]"
