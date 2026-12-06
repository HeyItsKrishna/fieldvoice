import re
import sys
from pathlib import Path

HERE = Path(__file__).parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).parent))

from config import GEMINI_LIVE_MODEL_ID
from retrieval import LocalRetriever
from tools import EscalationLog, InventoryStore, TicketStore, preview_action

SYSTEM_PROMPT = """You are FieldVoice, a voice-first assistant for field engineers at
Hyderabad Plant — Unit 2 (synthetic prototype). Answer ONLY from the retrieved
SOP / ticket / manual chunks and inventory rows given in this turn, and cite
every factual claim as FV-SOP-03 §4 / FV-TKT-104 / FV-INV-01.
If no retrieved chunk answers the question, say so plainly and propose
escalation to R. Sharma — never guess, never invent a reading or a stock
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
            location=os.environ.get("GOOGLE_CLOUD_LOCATION", "asia-southeast1"),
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


class FieldVoiceAgent:
    def __init__(self, retriever=None):
        self.retriever = retriever or LocalRetriever()
        self.inventory = InventoryStore()
        self.tickets = TicketStore()
        self.escalations = EscalationLog()
        self.previews = {}
        self.adk_agent = build_adk_agent(
            [self.raise_ticket, self.check_stock, self.escalate])


    def check_stock(self, query: str):
        hits = self.inventory.lookup(query)
        return {"query": query, "results": hits,
                "answer": ("; ".join(
                    f"{p['part_no']} ({p['part']}): {p['stock']} {p['unit']} in Bay 3, {p['status']}"
                    + (f", ETA {p['eta']}" if p.get("eta") else "") for p in hits)
                    if hits else "No matching part found in Bay 3 inventory.")}

    def raise_ticket(self, equipment: str, symptom: str, **kw):
        return self.tickets.create(equipment, symptom, **kw)

    def escalate(self, equipment: str, reason: str, ticket_id=None):
        return self.escalations.escalate(equipment, reason, ticket_id)


    def ask(self, query: str, top_k: int = 5):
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
                               "Hyderabad Plant Unit 2. I answer only from SOPs, "
                               "past tickets and manuals, with a citation for "
                               "every fact. I can raise a maintenance ticket, "
                               "check a spare part in stock, or escalate to "
                               "R. Sharma. If there's no SOP for something, "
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
                               "Hyderabad Plant Unit 2. Ask me about a pump, "
                               "a seal in stock, or the gland bolt torque."),
                    "citations": [], "hits": [], "no_match": False,
                    "actions": [], "stock": None}



        if any(k in low for k in ("bypass", "override", "skip loto", "without loto",
                                  "disable the trip", "disable trip", "bypass the trip")):
            pv = preview_action("escalate", {"equipment": self._equipment(heard),
                                             "reason": f"No SOP match for: {heard}"})
            self.previews[pv["preview_id"]] = pv
            return {"heard": heard,
                    "confirm_back": f"I heard: '{heard}'. Is that right?",
                    "answer": ("I don't have an SOP for that — bypassing a safety trip "
                               "or skipping lockout/tagout is not in any documented "
                               "procedure, and I won't guess. Please escalate to R. Sharma."),
                    "citations": [], "hits": [], "no_match": True,
                    "actions": [pv], "stock": None}
        try:
            hits = self.retriever.search(heard, top_k=top_k)
        except Exception:

            from retrieval import LocalRetriever
            hits = LocalRetriever().search(heard, top_k=top_k)
        if not self.retriever.is_match(hits):
            pv = preview_action("escalate", {"equipment": self._equipment(heard),
                                             "reason": f"No SOP match for: {heard}"})
            self.previews[pv["preview_id"]] = pv
            return {"heard": heard,
                    "confirm_back": f"I heard: '{heard}'. Is that right?",
                    "answer": ("I don't have an SOP or past ticket that answers that — "
                               "I won't guess. I can escalate this to R. Sharma."),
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
        actions = self._propose_actions(heard, hits, stock)
        for a in actions:
            self.previews[a["preview_id"]] = a
        return {"heard": heard,
                "confirm_back": f"I heard: '{heard}'. Is that right?",
                "answer": answer, "citations": citations,
                "hits": [{k: h[k] for k in ("chunk_id", "doc_id", "citation", "title", "score", "text")} for h in hits[:3]],
                "no_match": False, "actions": actions, "stock": stock}

    def _equipment(self, query):
        m = re.search(r"P-10[1-6]", query, re.I)
        return m.group(0).upper() if m else "P-103"

    def _propose_actions(self, query, hits, stock):
        q = query.lower()
        actions = []
        if any(w in q for w in ("vibration", "leak", "high", "fix", "ticket", "raise")):
            actions.append(preview_action("raise_ticket", {
                "equipment": self._equipment(query),
                "symptom": query, "diagnosis": hits[0]["citation"] if hits else ""}))
        if "stock" in q or "seal" in q:
            actions.append(preview_action("check_stock", {"query": query}))
        if any(w in q for w in ("escalat", "supervisor", "sharma")) or (stock and stock["results"] and stock["results"][0]["stock"] == 0):
            actions.append(preview_action("escalate", {
                "equipment": self._equipment(query),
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
