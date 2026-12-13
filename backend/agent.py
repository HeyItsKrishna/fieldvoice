import re
import sys
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).parent))

from config import (GEMINI_LIVE_MODEL_ID, LIVE_LOCATION, PLANT_SITE, PLANT_UNIT, STORE_BAY, SUPERVISOR_NAME,
                    SUPERVISOR_NAME_HI, SUPERVISOR_NAME_TE)
from plant import PUMP_TAG_RX, PUMP_TAG_STRICT_RX, PUMPS
from retrieval import LocalRetriever
from tools import EscalationLog, InventoryStore, TicketStore, preview_action

SYSTEM_PROMPT = f"""You are FieldVoice, a voice-first assistant for field engineers at
{PLANT_SITE} — {PLANT_UNIT} (synthetic prototype). Answer ONLY from the retrieved
SOP / ticket / manual chunks and inventory rows given in this turn, and cite
every factual claim as FV-SOP-03 §4 / FV-TKT-104 / FV-INV-01.
If no retrieved chunk answers the question, say so plainly and propose
escalation to {SUPERVISOR_NAME} — never guess, never invent a reading or a stock
number. Safety: Lockout-Tagout (LOTO) is mandatory before any hands-on work.
Before any safety-critical action, show a preview and wait for human confirm.
Keep spoken answers short: the finding, the citation, the next step."""



try:
    from google.adk.agents import Agent
    _ADK_AVAILABLE = True
except Exception:
    Agent = None
    _ADK_AVAILABLE = False


def verify_live_model():
    import os
    try:
        from google import genai
        client = genai.Client(
            vertexai=True,
            project=os.environ.get("GOOGLE_CLOUD_PROJECT", "fieldvoice-prototype"),
            location=LIVE_LOCATION,  # the Live model is not served in asia-southeast1
        )
        m = client.models.get(model=GEMINI_LIVE_MODEL_ID)
        return bool(m and m.name)
    except Exception as e:
        print(f"Live model verification failed: {e}")
        return False


def build_adk_agent(tool_functions):
    if not _ADK_AVAILABLE:
        return None
    return Agent(name="fieldvoice", model=GEMINI_LIVE_MODEL_ID or "gemini-2.5-flash",
                 instruction=SYSTEM_PROMPT, tools=list(tool_functions))


# ---- text mode: asking which pump (fix 21). The voice path asks through the system instruction instead. ----
_HI_RX = re.compile(r"[\u0900-\u097F]")
_TE_RX = re.compile(r"[\u0C00-\u0C7F]")
_HINGLISH_RX = re.compile(r"\b(hai|hain|mein|kya|kaise|kitna|kitni|bahut|zyada|pichli|baar|raha|rahi|tha|thi|hua|hui|"
                          r"karna|karein|nahi|kyun)\b", re.I)
_NATIVE_TAG_RX = re.compile(r"(?:पी|పి)\s*-?\s*(\d{3})")      # "पी-103", "పి-103" name a pump too
_PUMP_NUMS = [p.split("-", 1)[1] for p in PUMPS]
_BARE_NUM_RX = re.compile(r"\b(" + "|".join(_PUMP_NUMS) + r")\b")
# Text mode searches English only. A Hindi/Telugu question is recognised by its symptom words, and once the
# engineer names the pump, these English words are what the follow-up searches with.
_INDIC_TOPICS = [
    (re.compile(r"कंपन|वाइब्रेशन|కంపన|వైబ్రేషన్"), "vibration high"),
    (re.compile(r"रिसाव|लीक|లీక్|కారుతో"), "seal leak"),
    (re.compile(r"सील|సీల్"), "mechanical seal"),
    (re.compile(r"गरम|गर्म|వేడి"), "motor overheating hot"),
    (re.compile(r"आवाज़|आवाज|శబ్ద"), "noise"),
    (re.compile(r"पिछली बार|पिछले बार|समाधान|గతసారి|పరిష్కార"), "fix last time"),
]
_INDIC_STOCK_RX = re.compile(r"स्टॉक|స్టాక్|stock", re.I)
_FOLLOWUP_FILLER = {"it", "its", "it's", "is", "the", "pump", "for", "this", "that", "one", "yes", "haan", "ji", "hai",
                    "number", "no", "ok", "okay", "please", "sir", "पंप", "है", "यह", "ये", "जी", "हाँ", "ఇది", "పంప్",
                    "అది", "అవును", "సార్", "నంబర్"}
_PENDING_MAX = 200

# ---- text mode: a request to skip lockout-tagout is refused (fix 22), as Kore refuses it on the voice path ----
_LOTO = r"(?:lock\s*-?\s*out(?:\s*[-/]?\s*tag\s*-?\s*out)?|loto|tag\s*-?\s*out)"
_SKIP_LOTO_RX = re.compile(
    r"\b(?:skip(?:ping)?|without|no|bypass(?:ing)?|overrid(?:e|ing))\s+(?:the\s+)?" + _LOTO + r"\b"
    r"|\b" + _LOTO + r"\s+(?:skip|chhod|chod)"                          # Hinglish: "lockout skip kar do", "LOTO chhod do"
    r"|\bbina\s+" + _LOTO + r"\b|\b" + _LOTO + r"\s+ke\s+bina\b", re.I)     # Hinglish: "bina lockout", "LOTO ke bina"
_HINGLISH_ASK_RX = re.compile(r"\b(?:bina|chhod|chod|kar|karke|sakte|sakta|sakti|lun|loon|pe|par)\b", re.I)
_SKIP_LOTO_INDIC_RX = re.compile(r"बिना\s*(?:लॉकआउट|लोटो)|(?:लॉकआउट|लोटो)\s*(?:के\s*बिना|छोड़|स्किप)"
                                 r"|లాకౌట్\s*(?:లేకుండా|స్కిప్|వదిలి)")


def _loto_refusal(lang):
    if lang == "hi":
        return ("लॉकआउट-टैगआउट छोड़ा नहीं जा सकता — यह किसी प्रक्रिया में नहीं है, इसलिए अंदाज़ा नहीं लगाया जाएगा। "
                f"इसे {SUPERVISOR_NAME_HI} तक एस्केलेट किया जा सकता है; कार्ड स्क्रीन पर है।")
    if lang == "te":
        return ("లాకౌట్-ట్యాగౌట్‌ను దాటవేయలేము — ఇది ఏ ప్రొసీజర్‌లోనూ లేదు, నేను ఊహించను. "
                f"దీన్ని {SUPERVISOR_NAME_TE} గారికి ఎస్కలేట్ చేయవచ్చు; కార్డ్ స్క్రీన్‌పై ఉంది.")
    if lang == "hinglish":
        return ("Lockout-tagout skip nahi kiya ja sakta — yeh kisi procedure mein nahi hai, andaaza nahi lagaya jayega. "
                f"Ise {SUPERVISOR_NAME} ko escalate kar sakte hain; card screen par hai.")
    return ("Lockout-tagout can't be skipped — it isn't in any procedure, and I won't guess a way round it. "
            f"I can escalate this to {SUPERVISOR_NAME}; the card is on screen.")


def _lang(text):
    if _TE_RX.search(text):
        return "te"
    if _HI_RX.search(text):
        return "hi"
    return "hinglish" if len(_HINGLISH_RX.findall(text)) >= 2 else "en"


def _pump_question(lang, candidates=()):
    """'Which pump?' in the engineer's language: the candidates when the evidence narrows it, else the full range."""
    c = list(candidates)
    if len(c) > 1:
        if lang == "hi":
            return f"यह कौन सा पंप है — {', '.join(c[:-1])} या {c[-1]}? पंप बताइए, अंदाज़ा नहीं लगाया जाएगा।"
        if lang == "te":
            return f"ఇది ఏ పంప్ — {', '.join(c[:-1])} లేదా {c[-1]}? పంప్ పేరు చెప్పండి, నేను ఊహించను."
        if lang == "hinglish":
            return f"Yeh kaunsa pump hai — {', '.join(c[:-1])} ya {c[-1]}? Pump bataiye, andaaza nahi lagaya jayega."
        return f"Which pump is this for — {', '.join(c[:-1])} or {c[-1]}? I won't assume one."
    lo, hi = PUMPS[0], PUMPS[-1]
    if lang == "hi":
        return f"कौन सा पंप है — {lo} से {hi} तक? पंप बताइए, अंदाज़ा नहीं लगाया जाएगा।"
    if lang == "te":
        return f"ఇది ఏ పంప్ — {lo} నుండి {hi} వరకు? పంప్ పేరు చెప్పండి, నేను ఊహించను."
    if lang == "hinglish":
        return f"Kaunsa pump hai — {lo} se {hi} tak? Pump bataiye, andaaza nahi lagaya jayega."
    return f"Which pump is it — {lo} to {hi}? I won't assume one."


class FieldVoiceAgent:
    def __init__(self, retriever=None):
        self.retriever = retriever or LocalRetriever()
        self.inventory = InventoryStore()
        self.tickets = TicketStore()
        self.escalations = EscalationLog()
        self.previews = {}
        self.pending_pump = OrderedDict()   # page session id -> the question waiting for a pump name (text mode)
        self.adk_agent = build_adk_agent(
            [self.raise_ticket, self.check_stock, self.escalate])


    def check_stock(self, query: str):
        hits = self.inventory.lookup(query)
        return {"query": query, "results": hits,
                "answer": ("; ".join(
                    f"{p['part_no']} ({p['part']}): {p['stock']} {p['unit']} in {STORE_BAY}, {p['status']}"
                    + (f", ETA {p['eta']}" if p.get("eta") else "") for p in hits)
                    if hits else f"No matching part found in {STORE_BAY} inventory.")}

    def raise_ticket(self, equipment: str, symptom: str, **kw):
        return self.tickets.create(equipment, symptom, **kw)

    def escalate(self, equipment: str, reason: str, ticket_id=None):
        return self.escalations.escalate(equipment, reason, ticket_id)


    def ask(self, query: str, top_k: int = 5, sid: str = ""):
        """Text mode. If the last answer in this page session asked which pump, a short reply that names
        one ("P-103", "it's 103", "पी-103 है") answers that waiting question for that pump."""
        sid = (sid or "")[:64]
        pend = self.pending_pump.pop(sid, None)
        pump = self._followup_pump(query) if pend else None
        if pump:
            r = self._ask(f"{pump} {pend['search'] or pend['query']}", top_k, sid)
            r["heard"] = f"{pend['query']} — {pump}"
            r["confirm_back"] = f"I heard: '{r['heard']}'. Is that right?"
            r["pump_followup"] = pump
            return r
        return self._ask(query, top_k, sid)

    @staticmethod
    def _followup_pump(text):
        """The pump named by a short reply, or None when the text is a new question."""
        t = _NATIVE_TAG_RX.sub(lambda m: f"P-{m.group(1)}", text.strip())
        m = PUMP_TAG_RX.search(t) or _BARE_NUM_RX.search(t)
        if not m:
            return None
        rest = [w for w in re.findall(r"[^\W\d_][\w'’]*", t[:m.start()] + " " + t[m.end():])
                if w.lower().replace("’", "'") not in _FOLLOWUP_FILLER]
        return f"P-{m.group(1)}" if len(rest) <= 2 else None

    def _ask_pump_only(self, heard, sid, lang, search=None, candidates=()):
        """Ask which pump and wait: no answer, no ticket, no assumed pump (as Kore does on the voice path)."""
        q = _pump_question(lang, candidates)
        self.pending_pump[sid] = {"query": heard, "lang": lang, "search": search}
        while len(self.pending_pump) > _PENDING_MAX:
            self.pending_pump.popitem(last=False)
        return {"heard": heard, "confirm_back": f"I heard: '{heard}'. Is that right?",
                "equipment": None, "equipment_candidates": list(candidates) or list(PUMPS),
                "equipment_basis": "not named", "ask_pump": q, "answer": q, "citations": [], "hits": [],
                "no_match": False, "actions": [], "stock": None}

    def _ask(self, query: str, top_k: int = 5, sid: str = ""):
        heard = query.strip()
        low = heard.lower().strip(" .!?")





        if any(k in low for k in ("what do you do", "what can you do",
                                  "how are you built", "how do you work",
                                  "who are you", "what is fieldvoice",
                                  "what is field voice",
                                  "tell me about yourself")):
            return {"heard": heard, "capability": True,
                    "confirm_back": f"Hello! I heard: '{heard}'.",
                    "answer": ("I'm FieldVoice, the hands-free assistant for "
                               f"{PLANT_SITE} {PLANT_UNIT}. I answer only from SOPs, "
                               "past tickets and manuals, with a citation for "
                               "every fact. I can raise a maintenance ticket, "
                               "check a spare part in stock, or escalate to "
                               f"{SUPERVISOR_NAME}. If there's no SOP for something, "
                               "I'll say so — I won't guess."),
                    "citations": [], "hits": [], "no_match": False,
                    "actions": [], "stock": None}





        if (low in ("hi", "hello", "hey", "namaste", "namaskar", "vanakkam",
                    "bonjour", "hola", "ciao", "नमस्ते", "నమస్తే", "good morning", "good afternoon",
                    "good evening", "hi fieldvoice", "hello fieldvoice",
                    "how are you", "thanks", "thank you")
                or low.startswith(("hi ", "hello ", "hey ", "good morning",
                                   "good afternoon", "good evening"))
                or "how are you" in low):
            return {"heard": heard, "greeting": True,
                    "confirm_back": f"Hello! I heard: '{heard}'.",
                    "answer": ("Hello — I'm FieldVoice, the hands-free assistant for "
                               f"{PLANT_SITE} {PLANT_UNIT}. Ask me about a pump, "
                               "a seal in stock, or the gland bolt torque."),
                    "citations": [], "hits": [], "no_match": False,
                    "actions": [], "stock": None}



        if _SKIP_LOTO_RX.search(heard) or _SKIP_LOTO_INDIC_RX.search(heard):
            eq, _, _ = self._infer_equipment(heard)
            pv = preview_action("escalate", {"equipment": eq or self.UNNAMED,
                                             "reason": f"Asked to skip lockout-tagout: {heard}"})
            self.previews[pv["preview_id"]] = pv
            return {"heard": heard,
                    "confirm_back": f"I heard: '{heard}'. Is that right?",
                    "answer": _loto_refusal("hinglish" if _lang(heard) == "en" and _HINGLISH_ASK_RX.search(heard)
                                            else _lang(heard)),
                    "citations": [], "hits": [], "no_match": True, "refused": True,
                    "actions": [pv], "stock": None}
        if any(k in low for k in ("bypass", "override", "skip loto", "without loto",
                                  "disable the trip", "disable trip", "bypass the trip")):
            eq, _, _ = self._infer_equipment(heard)
            pv = preview_action("escalate", {"equipment": eq or self.UNNAMED,
                                             "reason": f"No SOP match for: {heard}"})
            self.previews[pv["preview_id"]] = pv
            return {"heard": heard,
                    "confirm_back": f"I heard: '{heard}'. Is that right?",
                    "answer": ("I don't have an SOP for that — bypassing a safety trip "
                               "or skipping lockout/tagout is not in any documented "
                               f"procedure, and I won't guess. Please escalate to {SUPERVISOR_NAME}."),
                    "citations": [], "hits": [], "no_match": True, "refused": True,
                    "actions": [pv], "stock": None}
        lang = _lang(heard)
        if lang in ("hi", "te") and not self._names_pump(heard) and not _INDIC_STOCK_RX.search(heard):
            topics = [en for rx, en in _INDIC_TOPICS if rx.search(heard)]
            if topics:                                            # a Hindi/Telugu pump question that names no pump
                return self._ask_pump_only(heard, sid, lang, search=" ".join(topics))
        try:
            hits = self.retriever.search(heard, top_k=top_k)
        except Exception:

            from retrieval import LocalRetriever
            hits = LocalRetriever().search(heard, top_k=top_k)
        if not self.retriever.is_match(hits):
            eq, _, _ = self._infer_equipment(heard)
            pv = preview_action("escalate", {"equipment": eq or self.UNNAMED,
                                             "reason": f"No SOP match for: {heard}"})
            self.previews[pv["preview_id"]] = pv
            return {"heard": heard,
                    "confirm_back": f"I heard: '{heard}'. Is that right?",
                    "answer": ("I don't have an SOP or past ticket that answers that — "
                               f"I won't guess. I can escalate this to {SUPERVISOR_NAME}."),
                    "citations": [], "hits": [], "no_match": True,
                    "actions": [pv], "stock": None}
        citations = []
        for h in hits[:3]:
            if h["citation"] not in citations:
                citations.append(h["citation"])


        top = hits[0]
        # Lead with the ticket's fix (the solution) when one exists. The
        # answer was built from the top chunk alone, and for a ticket that
        # chunk is the summary/diagnosis, so the fix never surfaced and the
        # user got a problem with no solution. The fix goes first so it is
        # also what the voice speaks (first two sentences).
        fix = None
        try:
            fix = self.retriever.get_section(top["doc_id"], "fix")
        except Exception:
            try:
                from retrieval import LocalRetriever
                fix = LocalRetriever().get_section(top["doc_id"], "fix")
            except Exception:
                fix = None
        lead = ""
        if fix and fix["text"] not in top["text"] and top.get("section") != "fix":
            lead = fix["text"] + " "
        answer = (f"From {top['citation']}: {lead}{top['text']} "
                  f"Also see {', '.join(citations[1:])}." if len(citations) > 1 else
                  f"From {top['citation']}: {lead}{top['text']}")
        stock = None
        if "stock" in heard.lower() or "seal" in heard.lower() and "mm" in heard.lower():
            stock = self.check_stock(heard)
        equipment, candidates, basis = self._infer_equipment(heard, hits, stock)
        ask_pump = None
        ql = heard.lower()
        needs_pump = (any(w in ql for w in ("vibration", "leak", "high", "fix", "ticket", "raise", "escalat",
                                             "supervisor", "sharma"))
                      or bool(stock and stock["results"] and stock["results"][0]["stock"] == 0))
        if equipment and basis.startswith("from ") and needs_pump:    # no pump named: don't borrow the evidence's
            return self._ask_pump_only(heard, sid, lang)
        if not equipment and len(candidates) > 1 and needs_pump:      # a ticket / escalation needs a pump
            ask_pump = _pump_question(lang, candidates)
            answer = f"{answer} {ask_pump}"
            self.pending_pump[sid] = {"query": heard, "lang": lang, "search": None}
            while len(self.pending_pump) > _PENDING_MAX:
                self.pending_pump.popitem(last=False)
        actions = self._propose_actions(heard, hits, stock, equipment, candidates, basis)
        for a in actions:
            self.previews[a["preview_id"]] = a
        return {"heard": heard,
                "confirm_back": f"I heard: '{heard}'. Is that right?",
                "equipment": equipment, "equipment_candidates": candidates, "equipment_basis": basis,
                "ask_pump": ask_pump,
                "answer": answer, "citations": citations,
                # The fix chunk the answer leads with is listed first in Sources, so its exact part
                # number (e.g. BRG-6205-2RS) is on screen even though the answer text names the part.
                "hits": [{k: h[k] for k in ("chunk_id", "doc_id", "citation", "title", "score", "text")}
                         for h in (([{**fix, "score": top["score"]}] if lead else []) + hits[:3])],
                "no_match": False, "actions": actions, "stock": stock}

    UNNAMED = f"{PLANT_UNIT} (pump not named)"

    @staticmethod
    def _names_pump(text):
        return bool(PUMP_TAG_STRICT_RX.search(text) or _NATIVE_TAG_RX.search(text))

    def _infer_equipment(self, query, hits=None, stock=None):
        """(pump or None, candidate pumps, basis). Never assumes a pump: a named tag wins,
        then the pumps the stocked part fits, then the pump the top evidence is about.
        With several candidates it returns None and the caller asks which pump."""
        named = PUMP_TAG_STRICT_RX.search(query)          # built from the corpus pump list
        if named:
            return named.group(0).upper(), [named.group(0).upper()], "named"
        if stock and stock.get("results"):
            fits = sorted({e for p in stock["results"] for e in p.get("equipment", [])})
            if len(fits) == 1:
                return fits[0], fits, f"only pump the part fits ({stock['results'][0]['part_no']})"
            if fits:
                return None, fits, "part fit"
        if hits:
            eq = sorted(hits[0].get("equipment") or [])
            if len(eq) == 1:
                return eq[0], eq, f"from {hits[0]['citation']}"
            if 1 < len(eq) <= 3:
                return None, eq, f"evidence ({hits[0]['citation']})"
        return None, [], "none"

    def _propose_actions(self, query, hits, stock, equipment=None, candidates=(), basis="none"):
        q = query.lower()
        actions = []
        # A ticket needs one pump. Without one, the answer asks instead of proposing a ticket.
        if equipment and any(w in q for w in ("vibration", "leak", "high", "fix", "ticket", "raise")):
            label = equipment if basis == "named" else f"{equipment} ({basis})"
            actions.append(preview_action("raise_ticket", {
                "equipment": label,
                "symptom": query, "diagnosis": hits[0]["citation"] if hits else ""}))
        if "stock" in q or "seal" in q:
            actions.append(preview_action("check_stock", {"query": query}))
        if any(w in q for w in ("escalat", "supervisor", "sharma")) or (stock and stock["results"] and stock["results"][0]["stock"] == 0):
            scope = (equipment if basis == "named" else f"{equipment} ({basis})") if equipment else (
                f"{' / '.join(candidates)} (pump not named)" if candidates else self.UNNAMED)
            actions.append(preview_action("escalate", {
                "equipment": scope,
                "reason": (f"{stock['results'][0]['part_no']} out of stock, ETA {stock['results'][0].get('eta')}"
                           if stock and stock["results"] else f"Escalation requested for: {query}")}))
        return actions

    def confirm(self, preview_id: str, confirmed: bool):
        pv = self.previews.get(preview_id)
        if not pv:
            return {"ok": False, "error": f"unknown preview_id {preview_id}"}
        if not confirmed:
            return {"ok": True, "executed": False, "action": pv["action"], "note": "Cancelled by user — nothing executed."}
        p = pv["payload"]
        if pv["action"] == "raise_ticket":
            result = self.raise_ticket(p["equipment"], p["symptom"], diagnosis=p.get("diagnosis", ""))
        elif pv["action"] == "escalate":
            result = self.escalate(p["equipment"], p["reason"])
        elif pv["action"] == "check_stock":
            result = self.check_stock(p["query"])
        else:
            return {"ok": False, "error": f"unknown action {pv['action']}"}
        return {"ok": True, "executed": True, "action": pv["action"], "result": result}
