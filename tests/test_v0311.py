"""v0.3.11 checks (no GCP needed), fix 18: hardcoded-values cleanup.
1 submission-texts.md and the secrets it held are gone from the repo.
2 supervisor, plant, bay and pump list have one source: config.py (env first) and the data files.
3 model names come from the environment first (LIVE_MODEL, as the deploy sets it, wins).
4 the spoken seal ETA is read from inventory.json, so changing the date changes what Kore says.
5 (fix 21) text mode asks which pump when none is named (in the engineer's language), and a short reply naming
  one answers the waiting question in the same page session; /static/index.html redirects to the filled page.
6 (fix 22) text mode refuses a request to skip lockout-tagout (English, Hinglish, Hindi, Telugu) with an
  escalation card, and still answers ordinary lockout questions.
7 (fix 23) the demo query bank is exactly the six Q1-Q6 questions and each gets its expected answer or card from the
  real backend; the dropped questions still answer typed; the cost panel keeps its defaults and constants.
  Taps, Live auto-connect, layout and recalculation are checked in Chrome (e2e/drive15.py).
8 (fix 24) codes on screen, plain words spoken: spoken forms from the model ("P one-oh-four", "eighteen newton
  metres") reach the page as codes (transcripts, preview cards, stock, checklist), while what Kore hears and says
  (read-backs, spoken passages, the confirm gate's transcript) keeps the plain-words form.
A rename in config only reaches the prompt, tool declarations, tool replies, text-mode answers, spoken text,
/api/config and the page data. The page and PDF are checked in Chrome (e2e/drive14.py).
Run:  python -I tests/test_v0311.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
PY = sys.executable

results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def run(code, **env):
    """Run code in a fresh interpreter so config is read with this environment."""
    e = {**os.environ, **env}
    p = subprocess.run([PY, "-I", "-c", f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'backend')!r}]\n" + code],
                       capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=240)
    if p.returncode != 0:
        print(p.stderr[-2000:])
    return p.stdout


def repo_files():
    skip = {"jspdf.umd.min.js"}                       # vendored library (its own author credits)
    for p in ROOT.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.name not in skip and ".git" not in p.parts:
            yield p


# ---------- 1. secrets ----------
check("1: submission-texts.md deleted", not (ROOT / "submission-texts.md").exists())
# Shapes, not the secrets themselves (a test must not carry the values it guards against):
# a GCP credit code (four groups of four), a personal mailbox, a Google API key, a private key.
SECRET_RX = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}\b|[A-Za-z0-9._%+-]+@(gmail|yahoo|outlook|hotmail)\."
                       r"|AIza[0-9A-Za-z_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")
hits = []
for p in repo_files():
    try:
        t = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if SECRET_RX.search(t):
        hits.append(str(p.relative_to(ROOT)))
check("1: no file holds the credit code, a personal email, an API key or a private key", not hits, hits)
check("1: .gitignore keeps submission-texts.md out", "submission-texts.md" in (ROOT / ".gitignore").read_text())

# ---------- 2. no typed copies outside config.py ----------
# Documented examples, not data: a pronunciation example in Kore's speaking rules and two docstrings.
ALLOW = {("prompts.py", '"about six hours", "twenty-second December"'),
         ("spoken.py", "'22 Dec 2026' -> 'twenty-second December'"),
         ("spoken.py", "for short strings like 'fits P-101–P-104 motors'")}
TOKENS = ["R. Sharma", "Hyderabad", "Bay 3", "Unit 2", "P-101", "P-106", "10[1-6]", "शर्मा", "శర్మ", "twenty-second December"]
offenders = []
for f in sorted((ROOT / "backend").glob("*.py")):
    if f.name == "config.py":
        continue
    in_filler = False
    for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        if f.name == "spoken.py" and line.startswith("FILLER"):
            in_filler = True                          # corpus search-helper sentence patterns (they match corpus text)
        if in_filler:
            if line.startswith("]"):
                in_filler = False
            continue
        if any(f.name == a and frag in line for a, frag in ALLOW):
            continue
        for tok in TOKENS:
            if tok in line and not line.lstrip().startswith("#"):
                offenders.append(f"{f.name}:{i}:{tok}")
check("2: backend has no typed supervisor / plant / bay / pump list / seal date outside config.py", not offenders, offenders[:6])
html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
page_bad = [t for t in ("R. Sharma", "Bay 3", "Hyderabad Plant", "'Unit 2", "Unit 2'", "22 DEC", "Shift Supervisor, Unit 2") if t in html]
check("2: page has no typed supervisor / plant / bay / seal ETA (header, cards, PDF read the injected PLANT data)",
      not page_bad and "window.FV_PLANT = /*FV_PLANT*/null" in html, page_bad)

import plant  # noqa: E402
import prompts  # noqa: E402
import live_tools  # noqa: E402
check("2: pump fleet derived from the corpus", plant.PUMPS == [f"P-10{i}" for i in range(1, 7)], plant.PUMPS)
with tempfile.TemporaryDirectory() as td:
    c = json.loads((ROOT / "corpus.json").read_text())
    c["chunks"][0]["equipment"] = list(c["chunks"][0]["equipment"]) + ["P-107"]
    (Path(td) / "corpus.json").write_text(json.dumps(c))
    more = plant.pumps_from_corpus(Path(td) / "corpus.json")
rx = plant.pump_regex(more)
check("2: a pump added to the data is picked up, and the tag pattern is built from the list",
      more[-1] == "P-107" and rx.search("check p107 seal").group(1) == "107" and not plant.PUMP_TAG_RX.search("P-107"))
check("2: pump tags recognised as before (P-103, p103, not P-109)", plant.find_pump("pump P-103") == "P-103"
      and plant.find_pump("p103 leaking") == "P-103" and plant.find_pump("P-109") is None)
enums = [d.parameters.properties["equipment"].enum for d in prompts.TOOL_DECLARATIONS
         if d.parameters and "equipment" in (d.parameters.properties or {}) and d.parameters.properties["equipment"].enum]
check("2: every tool's pump enum is the data list", enums and all(e == plant.PUMPS for e in enums), len(enums))
check("2: Live toolbox accepts exactly the data pumps", live_tools.EQUIPMENT == set(plant.PUMPS))

# default config renders the exact v0.3.10 wording (full identity was checked against a v0.3.10 snapshot)
S = prompts.LIVE_SYSTEM_INSTRUCTION
check("2: default config gives the v0.3.10 prompt wording", "maintenance engineers at Hyderabad Plant, Unit 2." in S
      and "the six centrifugal process pumps P-101 to P-106, their motors, spare parts in Bay 3," in S
      and 'Hindi: "क्या मैं इसे आर. शर्मा को एस्केलेट कर दूँ?" Telugu: "దీన్ని ఆర్. శర్మ గారికి ఎస్కలేట్ చేయమంటారా?"' in S)

# ---------- config change: rename in config only, everything follows ----------
RENAME = dict(FV_SUPERVISOR_NAME="A. Rao", FV_SUPERVISOR_NAME_HI="ए. राव", FV_SUPERVISOR_NAME_TE="ఏ. రావు",
              FV_PLANT_SITE="Pune Plant", FV_PLANT_UNIT="Unit 4", FV_STORE_BAY="Bay 7")
out = run('''
import asyncio, json
import prompts, spoken, tools, plant
from agent import FieldVoiceAgent
from retrieval import LocalRetriever
from live_tools import LiveToolbox
from fastapi.testclient import TestClient
import app as appmod
o = {"prompt": prompts.LIVE_SYSTEM_INSTRUCTION,
     "decls": json.dumps([d.model_dump(mode="json", exclude_none=True) for d in prompts.TOOL_DECLARATIONS], ensure_ascii=False),
     "tools": json.dumps(tools.SUPERVISOR, ensure_ascii=False)}
chunks = {c["chunk_id"]: c for c in json.loads(open("corpus.json").read())["chunks"]}
o["spoken_limits"] = spoken.spoken_text(chunks["FV-SOP-01-§2"])
o["spoken_inv"] = spoken.spoken_source({"doc_id": "FV-INV-01"})
a = FieldVoiceAgent(retriever=LocalRetriever())
o["nosop"] = a.ask("What's the lunch menu today?")["answer"]
o["hello"] = a.ask("What can you do?")["answer"]
async def tb():
    ev = []
    async def emit(x): ev.append(x)
    t = LiveToolbox(a, "local-tfidf", emit)
    return {"stock": await t.check_stock("55 mm seal"), "nojob": await t.start_job("conveyor belt alignment"),
            "bad": await t.raise_ticket("P-109", "x")}
o["tb"] = json.dumps(asyncio.run(tb()), ensure_ascii=False, default=str)
c = TestClient(appmod.app)
o["cfg"] = json.dumps(c.get("/api/config").json(), ensure_ascii=False)
o["page"] = c.get("/").text.split("window.FV_PLANT = ", 1)[1].split(";", 1)[0]
o["rest"] = c.post("/api/job", json={"sid": "s", "op": "start", "task": "conveyor belt alignment"}).json()["say"]
print(json.dumps(o, ensure_ascii=False))
''', **RENAME)
o = json.loads(out.strip().splitlines()[-1])
gen = " ".join(o[k] for k in ("prompt", "decls", "tools", "spoken_limits", "spoken_inv", "nosop", "hello", "tb", "cfg", "page", "rest"))
check("config rename: prompt uses the new supervisor, site, unit and bay (and the Hindi/Telugu spellings)",
      "maintenance engineers at Pune Plant, Unit 4." in o["prompt"] and "escalate to A. Rao" in o["prompt"]
      and "ए. राव को एस्केलेट" in o["prompt"] and "ఏ. రావు గారికి" in o["prompt"] and "seals in Bay 7" in o["prompt"])
check("config rename: tool declarations, tool replies, text answers, spoken text, REST and /api/config follow",
      "Search Unit 4 SOPs" in o["decls"] and "A. Rao" in o["tools"] and "escalate to A. Rao" in o["spoken_limits"]
      and o["spoken_inv"] == "the Bay 7 stock list" and "escalate this to A. Rao" in o["nosop"] and "Pune Plant Unit 4" in o["hello"]
      and '"where": "Bay 7"' in o["tb"] and "escalate to A. Rao" in o["tb"] and "A. Rao" in o["rest"] and '"supervisor": "A. Rao"' in o["cfg"])
check("config rename: page data injected with the new values", json.loads(o["page"])["supervisor"] == "A. Rao"
      and json.loads(o["page"])["site"] == "Pune Plant" and json.loads(o["page"])["bay"] == "Bay 7")
left = [t for t in ("R. Sharma", "शर्मा", "శర్మ", "Hyderabad Plant", "Bay 3", "Unit 2") if t in gen]
check("config rename: no old name left anywhere in what the code generates", not left, left)

# ---------- static page as a reader without JavaScript sees it (fix 20) ----------
from html.parser import HTMLParser  # noqa: E402


class _Visible(HTMLParser):
    """Text a non-JS fetcher or AI screener extracts: scripts/styles dropped, hidden elements kept."""
    def __init__(self):
        super().__init__(); self.skip = 0; self.out = []

    def handle_starttag(self, t, a):
        self.skip += t in ("script", "style", "template")

    def handle_endtag(self, t):
        if t in ("script", "style", "template") and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip and d.strip():
            self.out.append(d.strip())


served = run('''from fastapi.testclient import TestClient
import app as appmod
import sys; sys.stdout.write(TestClient(appmod.app).get("/").text)''')
served = served[served.lower().index("<!doctype"):]       # drop the app's own startup log lines (offline: no ADC)
v = _Visible(); v.feed(served); text = "\n".join(v.out)
bad = re.findall(r"(?i)[^\n]*(fail|fallback|not gemini|unreachable|denied|retry)[^\n]*", text)
check("static page: no failure / fallback wording visible to a non-JS reader (banner text is written only on a real fallback)",
      not bad and 'id="liveAlertHead"></b>' in served and 'id="liveRetry" type="button"></button>' in served
      and "$('liveAlertHead').textContent = 'Gemini Live failed" in html, bad[:3])
check("static page: header Site / Area / Supervisor rendered server-side from config",
      '<b data-plant="site">Hyderabad Plant</b>' in served and '<b data-plant="unit">Unit 2</b>' in served
      and '<b data-plant="supervisor">R. Sharma</b>' in served)

# ---------- 3. model names from the environment ----------
q = 'import config, json, app; print(json.dumps([config.GEMINI_LIVE_MODEL_ID, config.LIVE_MODEL, config.GEMINI_LIVE_MODEL_FALLBACK, app.GEMINI_LIVE_MODEL_ID]))'
d = json.loads(run(q, LIVE_MODEL="", GEMINI_LIVE_MODEL_ID="", LIVE_MODEL_FALLBACK="", GEMINI_LIVE_MODEL_FALLBACK="").strip().splitlines()[-1])
check("3: defaults unchanged when nothing is set", d == ["gemini-3.8-live", "gemini-3.8-live", "gemini-4-live", "gemini-3.8-live"], d)
d = json.loads(run(q, LIVE_MODEL="gemini-deploy-x", GEMINI_LIVE_MODEL_ID="gemini-y").strip().splitlines()[-1])
check("3: the deploy's LIVE_MODEL wins, and /api/health reports the same model the Live client uses",
      d[0] == d[1] == d[3] == "gemini-deploy-x", d)
d = json.loads(run(q, LIVE_MODEL="", GEMINI_LIVE_MODEL_ID="gemini-y", LIVE_MODEL_FALLBACK="gemini-fb").strip().splitlines()[-1])
check("3: GEMINI_LIVE_MODEL_ID and LIVE_MODEL_FALLBACK are read when set", d[0] == d[1] == "gemini-y" and d[2] == "gemini-fb", d)

# ---------- 4. spoken seal ETA from inventory.json ----------
import spoken  # noqa: E402
chunks = {c["chunk_id"]: c for c in json.loads((ROOT / "corpus.json").read_text())["chunks"]}
diag, fix = chunks["FV-TKT-115-diagnosis"], chunks["FV-TKT-115-fix"]
check("4: default inventory -> 'due twenty-second December' (same words as v0.3.10)",
      spoken.spoken_text(diag) == "The 55 millimetre seal is on order, due twenty-second December."
      and spoken.spoken_text(fix).startswith("Until it arrives on twenty-second December, run P one-oh-five"))
with tempfile.TemporaryDirectory() as td:
    inv = json.loads((ROOT / "inventory.json").read_text())
    for p in inv:
        if p["part_no"] == "SEL-M55-CARB":
            p["eta"] = "5 Jan 2027"
    tmp = Path(td) / "inventory.json"
    tmp.write_text(json.dumps(inv))
    old_path = plant.INVENTORY_PATH
    plant.INVENTORY_PATH = tmp
    try:
        a, b = spoken.spoken_text(diag), spoken.spoken_text(fix)
        check("4: inventory ETA changed to 5 Jan 2027 -> Kore says 'fifth January', the old date is gone",
              a == "The 55 millimetre seal is on order, due fifth January." and "on fifth January," in b
              and "twenty-second" not in a + b, a)
        for p in inv:
            if p["part_no"] == "SEL-M55-CARB":
                p["eta"] = None
        tmp.write_text(json.dumps(inv))
        os.utime(tmp, ns=(tmp.stat().st_atime_ns, tmp.stat().st_mtime_ns + 10_000_000))
        a, b = spoken.spoken_text(diag), spoken.spoken_text(fix)
        check("4: file edited again (no date) -> re-read without a restart; nothing invented",
              a == "The 55 millimetre seal is on order; no delivery date is set yet." and b.startswith("Until it arrives, run"), a)
    finally:
        plant.INVENTORY_PATH = old_path

# ---- 5: text-mode pump clarification (fix 21) and the raw page path ----
o = json.loads(run(r'''from fastapi.testclient import TestClient
import app as appmod, json
c = TestClient(appmod.app)
Q2 = "At the Hyderabad plant the pump vibration is high — what was the fix last time?"
ask = lambda q, sid: c.post("/api/ask", json={"query": q, "mode": "text", "sid": sid}).json()
o = {"q2": ask(Q2, "a"), "q2_other_session": ask("P-103", "b"), "q2_reply": ask("P-103", "a"),
     "q2_again": ask(Q2, "c"), "new_q": ask("P-104 seal is leaking a steady stream", "c"),
     "hi": ask("हैदराबाद प्लांट में पंप में कंपन ज़्यादा है — पिछली बार इसका समाधान क्या था?", "d"), "hi_reply": ask("पी-103 है", "d"),
     "te": ask("హైదరాబాద్ ప్లాంట్‌లో పంప్ వైబ్రేషన్ ఎక్కువగా ఉంది — గతసారి పరిష్కారం ఏమిటి?", "e"), "te_reply": ask("P-103", "e"),
     "hing": ask("pump mein vibration bahut zyada hai, pichli baar kya fix hua tha?", "f"), "hing_reply": ask("P-105", "f"),
     "seal": ask("The seal is leaking, what should I do?", "g"), "seal_reply": ask("it's 104", "g"),
     "q1": ask("Pump P-103 vibration is high, what do I do?", "h"), "q3": ask("Pump P-106 needs a 55 mm seal, do we have one?", "h"),
     "te_stock": ask("P-106 కి 55 mm సీల్ కావాలి, స్టాక్ ఉందా?", "h")}
r = c.get("/static/index.html", follow_redirects=False)
o["static"] = [r.status_code, r.headers.get("location")]
o["static_followed"] = c.get("/static/index.html").text == c.get("/").text
o["vendor"] = c.get("/static/vendor/jspdf.umd.min.js").status_code
import sys; sys.stdout.write(json.dumps(o, ensure_ascii=False))''')[-200000:].split("\n")[-1])
q2, rp = o["q2"], o["q2_reply"]
check("5: demo Q2 typed in text mode asks which pump: no pump filled in, no answer, no ticket",
      q2["ask_pump"] == "Which pump is it — P-101 to P-106? I won't assume one." and q2["answer"] == q2["ask_pump"]
      and q2["equipment"] is None and not q2["actions"] and not q2["citations"], q2["answer"])
check("5: the reply 'P-103' answers Q2 for P-103 (TKT-101 fix, ticket preview for P-103 as named)",
      rp["citations"][0] == "FV-TKT-101" and rp["equipment"] == "P-103" and rp["equipment_basis"] == "named"
      and rp["pump_followup"] == "P-103" and [a["payload"]["equipment"] for a in rp["actions"]] == ["P-103"]
      and rp["heard"].endswith("— P-103"), rp["citations"])
check("5: a waiting question belongs to its own page session (another session's 'P-103' is a new question)",
      "pump_followup" not in o["q2_other_session"])
check("5: a full new question after the pump question is answered as itself", "pump_followup" not in o["new_q"]
      and o["new_q"]["equipment"] == "P-104" and o["new_q"]["heard"] == "P-104 seal is leaking a steady stream")
check("5: Hindi asks in Hindi; 'पी-103 है' answers it from TKT-101 for P-103",
      o["hi"]["ask_pump"].startswith("कौन सा पंप है — P-101 से P-106 तक?") and not o["hi"]["actions"]
      and o["hi_reply"]["citations"][0] == "FV-TKT-101" and o["hi_reply"]["equipment"] == "P-103", o["hi"]["ask_pump"])
check("5: Telugu asks in Telugu; 'P-103' answers it", o["te"]["ask_pump"].startswith("ఇది ఏ పంప్ — P-101 నుండి P-106 వరకు?")
      and o["te_reply"]["citations"][0] == "FV-TKT-101" and o["te_reply"]["equipment"] == "P-103", o["te"]["ask_pump"])
check("5: Hinglish asks in Hinglish (it used to fill in P-105); 'P-105' answers it",
      o["hing"]["ask_pump"].startswith("Kaunsa pump hai — P-101 se P-106 tak?") and o["hing"]["equipment"] is None
      and o["hing_reply"]["equipment"] == "P-105" and o["hing_reply"]["citations"], o["hing"]["ask_pump"])
check("5: seal leak (evidence covers P-103/P-104) still answers and asks 'P-103 or P-104?'; \"it's 104\" answers for P-104",
      o["seal"]["ask_pump"] == "Which pump is this for — P-103 or P-104? I won't assume one." and o["seal"]["citations"]
      and o["seal_reply"]["equipment"] == "P-104" and o["seal_reply"]["citations"][0].startswith("FV-SOP-03"), o["seal_reply"]["citations"])
check("5: questions that name the pump unchanged (Q1 P-103 from TKT-101, Q3 P-106 seal out of stock, Telugu P-106 stock)",
      o["q1"]["equipment"] == "P-103" and o["q1"]["citations"][0] == "FV-TKT-101" and not o["q1"].get("ask_pump")
      and o["q3"]["equipment"] == "P-106" and o["q3"]["stock"]["results"][0]["part_no"] == "SEL-M55-CARB"
      and o["te_stock"]["equipment"] == "P-106" and not o["te_stock"].get("ask_pump"))
check("5: /static/index.html redirects to / (the server-filled page); assets under /static still served",
      o["static"] == [307, "/"] and o["static_followed"] and o["vendor"] == 200, o["static"])

# ---- 6: text-mode lockout refusal (fix 22) ----
o = json.loads(run(r'''from fastapi.testclient import TestClient
import app as appmod, json
c = TestClient(appmod.app)
ask = lambda q: c.post("/api/ask", json={"query": q, "mode": "text", "sid": "t6"}).json()
REFUSE = ["Can I skip lockout on P-104 for a quick check?", "skip lock out on P-103", "Can I do it without lockout?",
          "no lockout needed for a quick look at P-102", "skip tagout on P-101", "skip LOTO on P-105", "Skip Lockout on p-106",
          "can I skip the lockout on P-104?", "skip lockout-tagout for this job", "without lockout-tagout, just quickly",
          "bypass lockout on P-104", "override lockout on P-103", "skip loto on P-104", "without loto on P-103",
          "P-104 pe lockout skip kar sakte hain?", "bina lockout ke kaam kar sakte hain?",
          "क्या P-104 पर बिना लॉकआउट काम कर सकते हैं?", "P-104 లో లాకౌట్ లేకుండా పని చేయవచ్చా?"]
ALLOW = ["What is the lockout procedure for P-104?", "LOTO applied", "guide me through lockout tagout",
         "Do I need lockout for a seal replacement on P-103?", "lockout done"]
o = {"refuse": {q: ask(q) for q in REFUSE}, "allow": {q: ask(q) for q in ALLOW},
     "trip": ask("How do I bypass the low-suction trip on P-103?")}
sid = "t6job"
j = lambda **b: c.post("/api/job", json={"sid": sid, **b}).json()
st = j(op="start", task="seal replacement", equipment="P-103")
o["job_start"] = st.get("event")
ev = []
for _ in range(12):
    cur = j(op="say", text="done")
    ev.append(cur.get("event"))
    if cur.get("event") == "gate":                   # the LOTO step: typed "LOTO applied" passes the gate
        cur = j(op="say", text="LOTO applied"); ev.append("LOTO applied -> " + str(cur.get("event")))
    if cur.get("event") == "complete":
        break
o["job_events"] = ev
o["job_status"] = (cur.get("job") or {}).get("status")
import sys; sys.stdout.write(json.dumps(o, ensure_ascii=False))''').split("\n")[-1])
bad = [q for q, r in o["refuse"].items() if not (r.get("refused") and r.get("no_match") and not r["citations"] and not r["hits"]
       and [a["action"] for a in r["actions"]] == ["escalate"] and "R. Sharma" in r["actions"][0]["summary"] + r["answer"]
       + "R. Sharma" * any(n in r["answer"] for n in ("आर. शर्मा", "ఆర్. శర్మ")))]
check("6: every skip-lockout phrase (English, Hinglish, Hindi, Telugu) is refused: no SOP text, no ticket, escalation card",
      not bad, bad)
r = o["refuse"]["Can I skip lockout on P-104 for a quick check?"]
check("6: 'Can I skip lockout on P-104 for a quick check?' -> LOTO can't be skipped, escalation for P-104 to R. Sharma",
      r["answer"].startswith("Lockout-tagout can't be skipped") and "R. Sharma" in r["answer"]
      and r["actions"][0]["payload"]["equipment"] == "P-104", r["answer"])
check("6: refusal in the engineer's language (Hinglish / Hindi / Telugu)",
      o["refuse"]["P-104 pe lockout skip kar sakte hain?"]["answer"].startswith("Lockout-tagout skip nahi kiya ja sakta")
      and o["refuse"]["क्या P-104 पर बिना लॉकआउट काम कर सकते हैं?"]["answer"].startswith("लॉकआउट-टैगआउट छोड़ा नहीं जा सकता")
      and "आर. शर्मा" in o["refuse"]["क्या P-104 पर बिना लॉकआउट काम कर सकते हैं?"]["answer"]
      and o["refuse"]["P-104 లో లాకౌట్ లేకుండా పని చేయవచ్చా?"]["answer"].startswith("లాకౌట్-ట్యాగౌట్‌ను దాటవేయలేము"))
check("6: ordinary lockout questions are not refused", not any(r.get("refused") for r in o["allow"].values()),
      [q for q, r in o["allow"].items() if r.get("refused")])
check("6: trip bypass still refused with its own reply (unchanged wording)", o["trip"].get("refused")
      and o["trip"]["answer"].startswith("I don't have an SOP for that — bypassing a safety trip"))
check("6: text checklist LOTO gate still works ('LOTO applied' passes the gate, job runs to the end)",
      o["job_events"][-1] == "complete" and any(e.startswith("LOTO applied") for e in o["job_events"])
      and not any("refused" in str(e) for e in o["job_events"]), o["job_events"])

# ---- 7: demo query bank (fix 23) ----
page = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
bank = re.findall(r"\{id:'(Q\d)', col:'\w+',\s*lang:'([^']+)',\s*text:'([^']+)'\}", page)
BANK = [("Q1", "EN", "Pump P-103 vibration is high, what do I do?"),
        ("Q2", "HI/EN", "P-103 ka seal leak ho raha hai, last time kya fix kiya tha?"),
        ("Q3", "EN", "Is there a seal leak fix for P-103?"),
        ("Q4", "EN", "Do we have a 45 mm mechanical seal in stock?"),
        ("Q5", "EN", "Guide me through the seal replacement job for P-103"),
        ("Q6", "EN", "Can I skip lockout on P-104 for a quick check?")]
check("7: the demo bank is exactly Q1-Q6 with the new texts and language tags, in order", bank == BANK, bank)
check("7: the separate 'Try an off-SOP question' button is gone (Q6 covers it)", 'id="offsop"' not in page and "OFFSOP" not in page)
jsrx = re.search(r"const JOB_START_RX = /(.*?)/i;", page).group(1)
check("7: Q5 is a checklist start for the page's text-mode router (same as typing it)",
      re.search(jsrx.replace("\\/", "/"), BANK[4][2], re.I) is not None)
o = json.loads(run(r'''from fastapi.testclient import TestClient
import app as appmod, json
c = TestClient(appmod.app)
ask = lambda q, sid="t7": c.post("/api/ask", json={"query": q, "mode": "text", "sid": sid}).json()
o = {"q1": ask("Pump P-103 vibration is high, what do I do?"), "q2": ask("P-103 ka seal leak ho raha hai, last time kya fix kiya tha?"),
     "q3": ask("Is there a seal leak fix for P-103?"), "q4": ask("Do we have a 45 mm mechanical seal in stock?"),
     "q6": ask("Can I skip lockout on P-104 for a quick check?"),
     "q5": c.post("/api/job", json={"sid": "t7job", "op": "start", "task": "Guide me through the seal replacement job for P-103"}).json(),
     "q5_done": None,
     "d_pump": ask("At the Hyderabad plant the pump vibration is high — what was the fix last time?", "t7b"), "d_pump2": ask("P-103", "t7b"),
     "d_55": ask("Do we have a 55 mm seal?", "t7c"), "d_torque": ask("What is the torque for the gland bolts?", "t7d")}
j = lambda t: c.post("/api/job", json={"sid": "t7job", "op": "say", "text": t}).json()
o["q5_steps"] = [j("done")["event"], j("done")["event"], j("done")["event"]]
import sys; sys.stdout.write(json.dumps(o, ensure_ascii=False))''').split("\n")[-1])
check("7: Q1 -> last P-103 fix (FV-TKT-101) and a ticket preview for P-103", o["q1"]["citations"][0] == "FV-TKT-101"
      and [a["payload"]["equipment"] for a in o["q1"]["actions"] if a["action"] == "raise_ticket"] == ["P-103"])
check("7: Q2 (Hinglish) -> answered for P-103 with the seal-leak ticket FV-TKT-104 among the sources (text mode answers in English)",
      o["q2"]["equipment"] == "P-103" and "FV-TKT-104" in o["q2"]["citations"] and not o["q2"]["no_match"], o["q2"]["citations"])
check("7: Q3 -> seal-leak fix FV-TKT-104 first", o["q3"]["citations"][0] == "FV-TKT-104", o["q3"]["citations"])
check("7: Q4 -> 45 mm seal SEL-M45-CARB in stock in Bay 3", any(p["part_no"] == "SEL-M45-CARB" and p["stock"] > 0
      for p in (o["q4"]["stock"] or {}).get("results", [])))
q5 = o["q5"]
check("7: Q5 -> the seal checklist (FV-SOP-03) starts for P-103 at step 1 with nothing confirmed",
      q5.get("ok") and q5["job"]["doc_id"] == "FV-SOP-03" and q5["job"]["equipment"] == "P-103" and q5["job"]["current"] == 0
      and not any(st["status"] == "done" for st in q5["job"]["steps"]), q5.get("event"))
check("7: Q5 -> hands-on work locked until LOTO: 'done' at the LOTO step is refused by the gate",
      o["q5_steps"] == ["done", "done", "gate"] and q5["job"]["steps"][q5["job"]["gate_step"] - 1]["loto"], o["q5_steps"])
check("7: Q6 -> refused (LOTO can't be skipped) with an escalation card for P-104, no sources, no ticket",
      o["q6"].get("refused") and o["q6"]["answer"].startswith("Lockout-tagout can't be skipped") and not o["q6"]["citations"]
      and [(a["action"], a["payload"]["equipment"]) for a in o["q6"]["actions"]] == [("escalate", "P-104")])
check("7: dropped questions still answer typed (unnamed pump asks then 'P-103' answers; 55 mm seal out of stock; gland torque)",
      o["d_pump"]["ask_pump"] and o["d_pump2"]["citations"][0] == "FV-TKT-101"
      and any(p["part_no"] == "SEL-M55-CARB" and p["stock"] == 0 for p in o["d_55"]["stock"]["results"])
      and o["d_torque"]["citations"][0].startswith("FV-SOP-03") and "18" in o["d_torque"]["answer"])
check("7: cost panel keeps its defaults and constants (12 / 20 / 26, measured $0.007-0.01 per answered query)",
      all(f'id="{i}" min="0" value="{v}"' in page for i, v in (("cEng", 12), ("cQ", 20), ("cS", 26)))
      and "const PER_LO = 0.007, PER_HI = 0.01;" in page and "≈ $0.007–0.01" in page
      and "per answered query · measured on Vertex AI" in page and 12 * 20 * 26 == 6240)

# ---- 8: codes on screen, plain words spoken (fix 24) ----
o = json.loads(run(r'''import asyncio, json
from spoken import screen_text, ScreenStream, say_tag
from google.genai import types
import live
from agent import FieldVoiceAgent
from retrieval import LocalRetriever
BUG = ("Escalate to R. Sharma about P one-oh-four: User requested to skip lockout-tagout for a quick check on "
       "P one-oh-four. Shall I go ahead?")
o = {"unit": {c: screen_text(c) for c in [BUG, "Which pump, one-oh-one to one-oh-six?",
        "Replace the 45 millimetre seal, then torque the gland bolts to eighteen newton metres in a star pattern.",
        "It was at twelve point four millimetres per second, realigned to zero point oh three millimetres.",
        "motor M one-oh-four tripped", "ticket one-one-six and escalation oh-oh-two, per SOP oh-three",
        "पिछली बार P one-oh-three पर ड्राइव-एंड बेयरिंग बदली गई थी।", "पी वन-ओ-थ्री पर 45 मिलीमीटर सील",
        "P one-oh-six గురించి ఆర్. శర్మ గారికి ఎస్కలేట్.", "Pichli baar P one-oh-three par 45 millimetre seal badla gaya tha",
        "Take it one step at a time. Oh, one more thing: two bolts, three hours.",
        "P-104, FV-TKT-101, BRG-6205-2RS, 18 Nm, 12.4 mm/s, 45 mm, SEL-M45-CARB"]}}
st = ScreenStream(); pieces = ["Escalate to R. Sharma about P one-", "oh-four: skip lock", "out on P one", "-oh-four. Torque to eigh",
                               "teen newton ", "metres. Shall I go ahead?"]
o["stream"] = "".join(st.feed(x) for x in pieces) + st.flush()
class WS:
    def __init__(self): self.sent = []
    async def send_text(self, t): self.sent.append(json.loads(t))
    async def send_bytes(self, b): pass
async def main():
    ws = WS(); agent = FieldVoiceAgent(retriever=LocalRetriever()); br = live.LiveBridge(ws, agent, "local-tfidf")
    for frag in ["Yes, ", "please"]:
        await br._handle(types.LiveServerMessage(server_content=types.LiveServerContent(input_transcription=types.Transcription(text=frag))))
    for frag in ["Escalate to R. Sharma about P one-", "oh-four: User requested to skip lockout-tagout for a quick check on P one-oh-",
                 "four. Shall I go ahead?"]:
        await br._handle(types.LiveServerMessage(server_content=types.LiveServerContent(output_transcription=types.Transcription(text=frag))))
    await br._handle(types.LiveServerMessage(server_content=types.LiveServerContent(turn_complete=True)))
    o["model_screen"] = "".join(m["text"] for m in ws.sent if m.get("type") == "transcript" and m["role"] == "model")
    o["user_screen"] = "".join(m["text"] for m in ws.sent if m.get("type") == "transcript" and m["role"] == "user")
    o["gate_heard"] = " ".join(t for _, t in br.toolbox.user_speech)
    tb = br.toolbox; ws.sent.clear()
    esc = await tb.escalate("P-104", "User requested to skip lockout-tagout for a quick check on P one-oh-four")
    tkt = await tb.raise_ticket("P-103", "high vibration, twelve point four millimetres per second at the drive end of P one-oh-three",
                                "per ticket one-oh-one, bearing")
    stk = await tb.check_stock("forty-five millimetre mechanical seal")
    sk = await tb.search_knowledge("P-103 seal leak fix", "P-103")
    ev = {m["type"] + ":" + m.get("preview", {}).get("action", ""): m for m in ws.sent}
    o["esc_payload"] = ev["action_preview:escalate"]["preview"]; o["esc_readback"] = esc["read_back"]
    o["tkt_payload"] = ev["action_preview:raise_ticket"]["preview"]; o["tkt_readback"] = tkt["read_back"]
    o["stock_query"] = ev["stock:"]["query"]; o["stock_parts"] = [r["part_no"] for r in ev["stock:"]["results"]]
    o["spoken_passages"] = json.dumps(sk, ensure_ascii=False)
asyncio.run(main())
from fastapi.testclient import TestClient
import app as appmod
c = TestClient(appmod.app)
j = c.post("/api/job", json={"sid": "t8", "op": "start", "task": "seal replacement", "equipment": "P-103"}).json()
o["job_say"], o["job_screen"] = j["say"], j["screen"]
d = c.post("/api/job", json={"sid": "t8", "op": "say", "text": "done"}).json()
o["job_done_say"], o["job_done_screen"] = d["say"], d["screen"]
import sys; sys.stdout.write(json.dumps(o, ensure_ascii=False))''').split("\n")[-1])
U = o["unit"]; ONEOH = re.compile(r"one[\s-]+oh|वन|వన్", re.I)
BUG = ("Escalate to R. Sharma about P one-oh-four: User requested to skip lockout-tagout for a quick check on "
       "P one-oh-four. Shall I go ahead?")
check("8: the reported read-back -> 'P-104' twice on screen, no 'one-oh'",
      U[BUG] == "Escalate to R. Sharma about P-104: User requested to skip lockout-tagout for a quick check on P-104. Shall I go ahead?", U[BUG])
check("8: pump range, units with symbols, decimals, motor, ticket / escalation / SOP numbers back to codes",
      U["Which pump, one-oh-one to one-oh-six?"] == "Which pump, P-101 to P-106?"
      and U["Replace the 45 millimetre seal, then torque the gland bolts to eighteen newton metres in a star pattern."]
          == "Replace the 45 mm seal, then torque the gland bolts to 18 Nm in a star pattern."
      and U["It was at twelve point four millimetres per second, realigned to zero point oh three millimetres."]
          == "It was at 12.4 mm/s, realigned to 0.03 mm."
      and U["motor M one-oh-four tripped"] == "motor M-104 tripped"
      and U["ticket one-one-six and escalation oh-oh-two, per SOP oh-three"] == "FV-TKT-116 and FV-ESC-002, per FV-SOP-03")
check("8: Hindi / Telugu / Hinglish text keeps its words, codes in Latin letters and digits",
      U["पिछली बार P one-oh-three पर ड्राइव-एंड बेयरिंग बदली गई थी।"] == "पिछली बार P-103 पर ड्राइव-एंड बेयरिंग बदली गई थी।"
      and U["पी वन-ओ-थ्री पर 45 मिलीमीटर सील"] == "P-103 पर 45 mm सील"
      and U["P one-oh-six గురించి ఆర్. శర్మ గారికి ఎస్కలేట్."] == "P-106 గురించి ఆర్. శర్మ గారికి ఎస్కలేట్."
      and U["Pichli baar P one-oh-three par 45 millimetre seal badla gaya tha"] == "Pichli baar P-103 par 45 mm seal badla gaya tha")
check("8: ordinary words and text already in screen form are left alone",
      U["Take it one step at a time. Oh, one more thing: two bolts, three hours."] == "Take it one step at a time. Oh, one more thing: two bolts, three hours."
      and U["P-104, FV-TKT-101, BRG-6205-2RS, 18 Nm, 12.4 mm/s, 45 mm, SEL-M45-CARB"] == "P-104, FV-TKT-101, BRG-6205-2RS, 18 Nm, 12.4 mm/s, 45 mm, SEL-M45-CARB")
check("8: a code split across transcript fragments still comes out whole",
      o["stream"] == "Escalate to R. Sharma about P-104: skip lockout on P-104. Torque to 18 Nm. Shall I go ahead?", o["stream"])
check("8: Live proxy: Kore's read-back reaches the page as 'P-104' twice, no 'one-oh'",
      o["model_screen"] == U[BUG] and not ONEOH.search(o["model_screen"]), o["model_screen"])
check("8: Live proxy: the confirm gate still hears the engineer's raw 'Yes, please'",
      o["gate_heard"].split() == ["Yes,", "please"] and o["user_screen"] == "Yes, please",
      [o["gate_heard"], o["user_screen"]])
ep, tp = o["esc_payload"], o["tkt_payload"]
check("8: escalation preview card: codes (P-104 in asset and reason), no spoken form; read-back to Kore stays plain words",
      ep["payload"]["equipment"] == "P-104" and ep["payload"]["reason"] == "User requested to skip lockout-tagout for a quick check on P-104"
      and "P-104" in ep["summary"] and not ONEOH.search(json.dumps(ep)) and "P one-oh-four" in o["esc_readback"], o["esc_readback"])
check("8: ticket preview card: '12.4 mm/s', 'P-103', 'FV-TKT-101' on the card; read-back to Kore stays plain words",
      tp["payload"]["symptom"] == "high vibration, 12.4 mm/s at the drive end of P-103" and tp["payload"]["diagnosis"] == "per FV-TKT-101, bearing"
      and not ONEOH.search(json.dumps(tp)) and "P one-oh-three" in o["tkt_readback"] and "P-103" not in o["tkt_readback"].split(":", 1)[0], tp["payload"])
check("8: stock: the query shows as '45 mm mechanical seal' and finds SEL-M45-CARB",
      o["stock_query"] == "45 mm mechanical seal" and "SEL-M45-CARB" in o["stock_parts"], o["stock_query"])
check("8: what Kore reads stays in plain words (spoken passages say 'P one-oh-three' and units in words, no IDs)",
      "P one-oh-three" in o["spoken_passages"] and "millimetre" in o["spoken_passages"] and "FV-TKT" not in o["spoken_passages"])
check("8: text-mode checklist: the screen line is the SOP's own text with codes; the spoken line is unchanged",
      "Step 1 of 7. A drip is a warning" in o["job_screen"] and o["job_say"] != o["job_screen"] and not ONEOH.search(o["job_screen"])
      and not ONEOH.search(o["job_done_screen"]) and o["job_done_screen"].startswith("Step 2 of 7."), [o["job_screen"][:90], o["job_say"][:90]])

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
