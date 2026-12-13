"""Guided SOP checklist jobs (fix 14).

Steps come only from the corpus: every chunk of one SOP or safety note, in section order, with its own
citation. Nothing is written here that is not in a chunk. The job is matched on the document's real title
(plus 'LOTO' read as 'lockout tagout'), and refused if the document does not cover the pump.

A Job is a small state machine: done/next, repeat, pause, resume, stop. Skip and bypass are always refused.
The lockout-tagout step of a hands-on SOP is a gate: it is only passed when the engineer says LOTO is applied
(or ticks the LOTO box and taps Done). A step is never marked done without the engineer's own confirmation;
the caller (live_tools.py) checks the engineer's words or tap before calling Job.done().
"""
import json
import os
import re
import time
from pathlib import Path

from spoken import _FILLER_RE, HANDS_ON_DOCS, say_tag, spoken_text

_ROOT = Path(__file__).resolve().parent.parent
_CORPUS = Path(os.environ.get("CORPUS_PATH", _ROOT / "corpus.json"))
_SEQ = {"n": 0}                    # job numbers; a resumed job reserves its number so no ID is reused


def _next_id():
    _SEQ["n"] += 1
    return f"JOB-{_SEQ['n']:03d}"


def _reserve(job_id):
    m = re.fullmatch(r"JOB-(\d{3})", job_id or "")
    if m:
        _SEQ["n"] = max(_SEQ["n"], int(m.group(1)))


def display_text(chunk):
    """The SOP wording a person reads: the chunk text without the search-helper sentences that were
    added to it for retrieval (the same list the spoken view drops). The search corpus is not changed."""
    t = chunk["text"]
    for rx in _FILLER_RE:
        t = rx.sub("", t)
    return re.sub(r"\s{2,}", " ", t).strip()

# ---------------- library (built once from corpus.json) ----------------
_STOP = {"start", "begin", "job", "task", "the", "a", "an", "me", "guide", "through", "walk", "take", "help", "do",
         "please", "procedure", "sop", "steps", "step", "checklist", "on", "for", "of", "to", "with", "and", "pump",
         "pumps", "unit", "now", "let", "lets", "us", "i", "want", "need", "run", "go", "carry", "out", "work",
         "hands", "before", "all", "after", "mandatory", "can", "you", "my", "our", "this", "that", "is", "it"}


def _stem(w):
    """Crude suffix strip, repeated until stable, so 'replacement', 'replace' and 'replacing' meet."""
    while True:
        for suf in ("ments", "ment", "ings", "ing", "ions", "ion", "es", "s", "e"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        else:
            return w


def _tokens(text):
    t = re.sub(r"\bLOTO\b", "lockout tagout", text or "", flags=re.I)
    t = re.sub(r"\bP-?\d{3}\b|\bM-?\d{3}\b", " ", t)
    return {_stem(w) for w in re.findall(r"[a-z]+", t.lower()) if w not in _STOP}


def _load():
    chunks = json.loads(_CORPUS.read_text())["chunks"]
    docs = {}
    for c in chunks:
        if c["doc_type"] not in ("SOP", "SAFETY"):
            continue
        d = docs.setdefault(c["doc_id"], {"doc_id": c["doc_id"], "title": c["title"],
                                          "equipment": list(c["equipment"]), "chunks": []})
        d["chunks"].append(c)
    for d in docs.values():
        d["chunks"].sort(key=lambda c: int(re.sub(r"\D", "", c["section"]) or 0))
        d["tokens"] = _tokens(d["title"])
    return docs, {c["chunk_id"]: c for c in chunks}


DOCS, CHUNKS = _load()
_ACTIONS = {_stem(w) for w in ("replace", "replacement", "inspect", "inspection", "clean", "cleaning", "change",
                               "check", "fit", "fix", "repair", "diagnose", "diagnosis", "recognise", "confirm",
                               "contain", "protect", "identify", "first", "second", "level", "high", "near")}
_LOTO_STEP = re.compile(r"\bLOTO\b|\block and tag\b", re.I)


def find_job(task, equipment=None):
    """Best SOP/safety document for the task, by its real title. Returns (doc, None) or (None, reason)."""
    q = _tokens(task)
    if not q:
        return None, "no_task"
    best, best_score = None, 0.0
    for d in sorted(DOCS.values(), key=lambda d: d["doc_id"]):
        hit = q & d["tokens"]
        if not hit - _ACTIONS:                    # a verb alone ('replace the valve') is not a match
            continue
        score = len(hit) / len(q)
        if score > best_score:
            best, best_score = d, score
    if not best or best_score < 0.5:
        return None, "no_sop"
    if equipment and equipment not in best["equipment"]:
        return best, "not_for_equipment"
    return best, None


# ---------------- plain words for critical values ----------------
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _int_words(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + _int_words(n % 100))
    return str(n)


def num_words(s):
    if "." in s:
        a, b = s.split(".", 1)
        return _int_words(int(a)) + " point " + " ".join(_ONES[int(ch)] for ch in b)
    return _int_words(int(s))


_UNIT_WORDS = r"(newton metres?|millimetres? per second|millimetres?|minutes?|hours?|days?|degrees?|bar|percent|" \
              r"seconds?|metres?|litres?|mm/s|mm|Nm|°C|min|hrs?)"
_VALUE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:–|-|to)?\s*(\d+(?:\.\d+)?)?\s*" + _UNIT_WORDS + r"\b", re.I)
_UNIT_SAY = {"nm": "newton metres", "mm": "millimetres", "mm/s": "millimetres per second", "°c": "degrees Celsius",
             "min": "minutes", "hr": "hours", "hrs": "hours"}


def plain_values(text):
    """'18 newton metres' -> 'eighteen newton metres'. Returns (text, [values in words])."""
    found = []

    def rep(m):
        unit = _UNIT_SAY.get(m.group(3).lower(), m.group(3))
        words = num_words(m.group(1)) + (" to " + num_words(m.group(2)) if m.group(2) else "") + " " + unit
        found.append(words)
        return words
    return _VALUE.sub(rep, text), found


# ---------------- commands in the engineer's words ----------------
DONE_PHRASES = [
    "done", "finished", "complete", "completed", "next", "next step", "move on", "ok next", "okay next",
    "ho gaya", "ho gayi", "hogaya", "ho gya", "kar diya", "kar liya", "agla", "agla step", "aage chalo",
    "हो गया", "हो गई", "हो गयी", "कर दिया", "कर लिया", "अगला", "अगला स्टेप", "आगे चलो", "डन",
    "ayyindi", "aipoyindi", "purthi", "poorthi", "taruvata", "next cheppu",
    "అయింది", "అయిపోయింది", "పూర్తయింది", "పూర్తి", "తర్వాత", "తరువాత", "నెక్స్ట్", "డన్",
]
NOT_DONE_PHRASES = ["not done", "not finished", "not yet", "not complete", "nahi hua", "abhi nahi", "नहीं हुआ",
                    "अभी नहीं", "inka ledu", "kaaledu", "ఇంకా లేదు", "కాలేదు", "wait", "ruko", "रुको", "ఆగండి"]
LOTO_PHRASES = ["loto applied", "loto done", "loto is on", "locked out", "locked and tagged", "lock and tag done",
                "lockout done", "lockout applied", "lock applied", "locked", "tagged", "zero energy",
                "lock laga diya", "lock lag gaya", "loto ho gaya", "लॉक लगा दिया", "लॉक लग गया", "ताला लगा दिया",
                "लोटो हो गया", "लॉकआउट हो गया", "lock vesanu", "lock vesam", "loto ayyindi",
                "లాక్ వేశాను", "లాక్ వేశాం", "లాక్ చేశాను", "లోటో అయింది", "లాకౌట్ అయింది", "తాళం వేశాను"]
REPEAT_PHRASES = ["repeat", "again", "say again", "say that again", "one more time", "phir se", "dobara", "fir se",
                  "फिर से", "दोबारा", "malli", "malli cheppu", "మళ్ళీ", "మళ్లీ", "మరోసారి"]
PAUSE_PHRASES = ["pause", "hold the job", "pause the job", "ek minute", "थोड़ा रुको", "job roko", "pause karo",
                 "ఒక్క నిమిషం", "pause cheyyandi"]
RESUME_PHRASES = ["resume", "continue", "carry on", "lets continue", "chalo", "phir shuru", "jari rakho", "चलो",
                  "जारी रखो", "शुरू करो", "konasaginchu", "continue cheyyandi", "కొనసాగించు", "కొనసాగించండి"]
STOP_PHRASES = ["stop the job", "stop job", "stop this job", "end the job", "cancel the job", "abort the job", "abort",
                "job band karo", "job band kar do", "job rok do", "kaam band karo", "जॉब बंद करो", "जॉब रोक दो",
                "काम बंद करो", "job aapandi", "pani aapandi", "జాబ్ ఆపండి", "పని ఆపండి", "జాబ్ ఆపేయండి"]   # never a bare "stop"
SKIP_PHRASES = ["skip", "bypass", "jump", "leave it", "we can skip", "chhod do", "skip karo", "छोड़ दो", "स्किप",
                "వదిలేయండి", "స్కిప్"]
_PUNCT = re.compile(r"[\s.,!?;:'\"()\[\]\-–—।॥]+")


def _norm(text):
    return " " + _PUNCT.sub(" ", (text or "").lower()).strip() + " "


def heard(text, phrases):
    t = _norm(text)
    return any(" " + p + " " in t for p in phrases)


def heard_done(text):
    """The engineer's last word on this step is 'done' (or next), not 'not done' / 'wait'."""
    t = _norm(text)
    for p in sorted(NOT_DONE_PHRASES, key=len, reverse=True):     # mark negations first, so 'not done' is not 'done'
        t = t.replace(" " + p + " ", " \x00 ")
    d = max((t.rfind(" " + p + " ") for p in DONE_PHRASES), default=-1)
    return d >= 0 and d > t.rfind("\x00")


# ---------------- the job ----------------
class Job:
    def __init__(self, doc, equipment=None):
        self.id = _next_id()
        self.doc_id, self.title, self.equipment = doc["doc_id"], doc["title"], equipment
        short = re.sub(r"\s*\(.*?\)", "", doc["title"]).split(":")[0].strip()
        self.title_short = " ".join(w if w.isupper() else w.lower() for w in short.split())
        self.steps = []
        gate_done = False
        for c in doc["chunks"]:
            spoken, values = plain_values(spoken_text(c))
            text = display_text(c)
            gate = (not gate_done) and doc["doc_id"] in HANDS_ON_DOCS and bool(_LOTO_STEP.search(text))
            gate_done = gate_done or gate
            self.steps.append({"n": len(self.steps) + 1, "section": c["section"], "citation": c["citation"],
                               "text": text, "spoken": spoken, "loto": gate, "critical": values,
                               "status": "todo", "via": None, "at": None})
        self.cur = 0
        self.status = "active"                  # active | paused | stopped | completed
        self.loto = None                        # how LOTO was confirmed: 'voice' | 'tap'
        self.started, self.started_mono = time.time(), time.monotonic()
        self.ended = None
        self.refusals = 0                       # skip / bypass requests refused
        self.presented_at = time.monotonic()    # when the current step was given; its 'done' must come after

    # -- views --
    @property
    def step(self):
        return self.steps[self.cur] if self.cur < len(self.steps) else None

    @property
    def gate_n(self):
        """Step number of the lockout-tagout gate, or None for a job without one."""
        return next((s["n"] for s in self.steps if s["loto"]), None)

    def citation(self):
        return self.steps[0]["citation"].split(" §")[0] if self.steps else self.doc_id

    def say_step(self):
        s = self.step
        if not s:
            return None
        out = {"step": s["n"], "of": len(self.steps), "say": s["spoken"]}
        if s["loto"]:
            out["gate"] = ("This is the lockout-tagout gate. Ask the engineer to lock and tag, prove zero energy, "
                           "then say 'LOTO applied'. Do not go on until they do.")
        if s["critical"]:
            out["critical_values"] = s["critical"]
        return out

    def outcome(self):
        n, total = sum(1 for s in self.steps if s["status"] == "done"), len(self.steps)
        loto = (f" LOTO confirmed by {self.loto.replace('typed', 'typed entry')}." if self.loto else "") + (
            f" {self.refusals} skip request{'s' if self.refusals != 1 else ''} refused." if self.refusals else "")
        if self.status == "completed":
            return f"Completed: {total} of {total} steps confirmed by the engineer.{loto}"
        at = self.step
        where = f"step {at['n']} of {total} ({at['citation']})" if at else f"step {total} of {total}"
        done = f"steps 1-{n} confirmed done" if n > 1 else ("step 1 confirmed done" if n == 1 else "no steps confirmed")
        if self.status == "stopped":
            return f"Stopped by the engineer at {where}; {done}; the rest not done.{loto}"
        if self.status == "paused":
            return f"Paused at {where}; {done}.{loto}"
        return f"Not finished: at {where}; {done}.{loto}"

    def spoken_outcome(self):
        total = len(self.steps)
        if self.status == "completed":
            return "completed with both steps confirmed" if total == 2 else \
                f"completed with all {num_words(str(total))} steps confirmed"
        n = self.step["n"] if self.step else total
        word = {"stopped": "stopped", "paused": "paused"}.get(self.status, "still in progress")
        return f"{word} at step {num_words(str(n))} of {num_words(str(total))}"

    def state(self):
        return {"id": self.id, "doc_id": self.doc_id, "title": self.title, "title_short": self.title_short,
                "citation": self.citation(), "equipment": self.equipment, "status": self.status,
                "current": self.cur, "loto": self.loto, "outcome": self.outcome(), "refusals": self.refusals,
                "gate_step": self.gate_n,
                "spoken_outcome": self.spoken_outcome(),
                "steps": [{k: s[k] for k in ("n", "section", "citation", "text", "loto", "critical", "status",
                                              "via", "at")} for s in self.steps]}

    # -- transitions (the caller has already verified the engineer's words or tap) --
    def done(self, via, loto_ok=False):
        s = self.step
        if self.status != "active" or not s:
            return {"ok": False, "error": f"The job is {self.status}."}
        if s["loto"] and not loto_ok:
            return {"ok": False, "blocked_by_gate": True,
                    "error": "LOTO gate: the engineer has not confirmed lockout-tagout. Ask them to lock and tag, "
                             "prove zero energy, then say 'LOTO applied'. Do not go on."}
        s.update(status="done", via=via, at=time.strftime("%H:%M"))
        if s["loto"]:
            self.loto = via
        self.cur += 1
        self.presented_at = time.monotonic()
        if self.cur >= len(self.steps):
            self.status, self.ended = "completed", time.time()
        return {"ok": True}

    def pause(self):
        if self.status == "active":
            self.status = "paused"
        return {"ok": True}

    def resume(self):
        if self.status == "paused":
            self.status = "active"
            self.presented_at = time.monotonic()
        return {"ok": True}

    def stop(self):
        if self.status in ("active", "paused"):
            self.status, self.ended = "stopped", time.time()
        return {"ok": True}

    def tag(self):
        return say_tag(self.equipment) if self.equipment else "the pump"


# ---------------- resume after a dropped connection (fix 16A) ----------------
def resume_job(snap):
    """Rebuild a running job from the page's record after a reconnect. The steps come from the SOP again;
    only the steps the page shows as confirmed (in order, from step 1) are ticked, and the LOTO gate is
    passed only if its own step was one of them. Anything inconsistent is refused, never guessed."""
    if not isinstance(snap, dict):
        raise ValueError("no job record")
    doc = DOCS.get(str(snap.get("doc_id", "")))
    if not doc:
        raise ValueError("unknown SOP")
    eq = snap.get("equipment") or None
    if eq and eq not in doc["equipment"]:
        raise ValueError(f"{doc['doc_id']} does not cover {eq}")
    job_id = str(snap.get("id", ""))
    if not re.fullmatch(r"JOB-\d{3}", job_id):
        raise ValueError("bad job id")
    done = snap.get("done") or []
    nums = [d.get("n") for d in done if isinstance(d, dict)]
    j = Job(doc, eq)
    if nums != list(range(1, len(nums) + 1)) or len(nums) >= len(j.steps):
        raise ValueError("confirmed steps are not a run from step 1, or the job is already finished")
    j.id = job_id
    _reserve(job_id)
    for d in done:
        via = d.get("via") if d.get("via") in ("voice", "tap", "typed") else "voice"
        s = j.steps[d["n"] - 1]
        s.update(status="done", via=via, at=str(d.get("at") or "")[:5] or None)
        if s["loto"]:
            j.loto = via
    j.cur = len(nums)
    j.refusals = max(0, int(snap.get("refusals") or 0))
    j.status = "paused" if snap.get("status") == "paused" else "active"
    j.presented_at = time.monotonic()        # a 'done' said before the drop never counts for the next step
    return j
