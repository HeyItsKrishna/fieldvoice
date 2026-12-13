import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from config import PLANT, PLANT_SITE, PLANT_UNIT, SUPERVISOR_NAME, SUPERVISOR_ROLE

HERE = Path(__file__).parent.parent
SUPERVISOR = {"name": SUPERVISOR_NAME, "role": f"{SUPERVISOR_ROLE}, {PLANT_UNIT}", "plant": f"{PLANT_SITE} — {PLANT_UNIT}"}


def _load_inventory():
    from plant import INVENTORY_PATH                # one inventory file for stock answers and spoken dates
    return json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))


class InventoryStore:
    def __init__(self):
        self.parts = _load_inventory()

    def lookup(self, query: str):
        q = query.lower()
        size = re.search(r"(\d+)\s*mm", q)
        part_no = re.search(r"(brg|sel|imp|cpl|oil)-[a-z0-9-]+", q)
        hits = []
        for p in self.parts:
            score = 0
            if part_no and p["part_no"].lower() == part_no.group(0):
                score += 10
            if size and f"{size.group(1)} mm" in p["part"]:
                score += 10
            if size and size.group(1) in p["part_no"]:
                score += 5
            for kw in ("seal", "bearing", "impeller", "coupling", "spider", "oil"):
                if kw in q and kw in p["part"].lower():
                    score += 2
            if score:
                hits.append((score, p))
        hits.sort(key=lambda x: -x[0])



        if hits and hits[0][0] >= 10:
            return [p for s, p in hits if s >= 10]
        return [p for _, p in hits]

    def get(self, part_no: str):
        for p in self.parts:
            if p["part_no"].lower() == part_no.lower():
                return p
        return None


class TicketStore:

    def __init__(self):
        self.tickets = {}
        self._next = 116

    def create(self, equipment, symptom, diagnosis="", proposed_fix="", priority="normal"):
        tid = f"FV-TKT-{self._next}"
        self._next += 1
        t = {"ticket_id": tid, "equipment": equipment, "symptom": symptom,
             "diagnosis": diagnosis, "proposed_fix": proposed_fix, "priority": priority,
             "status": "open", "created_at": datetime.now(timezone.utc).isoformat(),
             "plant": PLANT}
        self.tickets[tid] = t
        return t

    def get(self, ticket_id):
        return self.tickets.get(ticket_id.upper())

    def list(self):
        return list(self.tickets.values())


class EscalationLog:
    def __init__(self):
        self.entries = []

    def escalate(self, equipment, reason, ticket_id=None, severity="high"):
        e = {"escalation_id": f"FV-ESC-{len(self.entries)+1:03d}",
             "to": SUPERVISOR, "equipment": equipment, "reason": reason,
             "ticket_id": ticket_id, "severity": severity,
             "created_at": datetime.now(timezone.utc).isoformat(), "status": "notified"}
        self.entries.append(e)
        return e



def preview_action(action: str, payload: dict):
    needs_confirm = action in ("raise_ticket", "escalate")
    summaries = {
        "raise_ticket": f"Raise ticket for {payload.get('equipment')}: {payload.get('symptom')}",
        "check_stock": f"Check stock for {payload.get('query')}",
        "escalate": f"Escalate to {SUPERVISOR['name']} ({SUPERVISOR['role']}): {payload.get('reason')}",
    }
    return {"preview_id": f"pv-{uuid.uuid4().hex[:8]}", "action": action,
            "summary": summaries.get(action, action), "payload": payload,
            "requires_confirm": needs_confirm,
            "safety_note": "LOTO is mandatory before any hands-on work (FV-SAF-01)." if needs_confirm else None}
