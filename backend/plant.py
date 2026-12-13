"""Plant facts in one place (fix 18): names from config.py (environment first), the pump fleet and the
spare-part dates from the data files. Nothing else in the code types the supervisor, plant, bay or pump list.
"""
import json
import os
import re
from pathlib import Path

import config

_ROOT = Path(__file__).resolve().parent.parent
CORPUS_PATH = Path(os.environ.get("CORPUS_PATH", _ROOT / "corpus.json"))
INVENTORY_PATH = Path(os.environ.get("INVENTORY_PATH", _ROOT / "inventory.json"))

SUPERVISOR = config.SUPERVISOR_NAME
SUPERVISOR_ROLE = config.SUPERVISOR_ROLE
SITE, UNIT, AREA, BAY = config.PLANT_SITE, config.PLANT_UNIT, config.PLANT_AREA, config.STORE_BAY


def pumps_from_corpus(path=CORPUS_PATH):
    """The pump fleet is whatever pumps the plant documents cover (P-nnn tags in the corpus equipment lists)."""
    chunks = json.loads(Path(path).read_text(encoding="utf-8"))["chunks"]
    return sorted({e for c in chunks for e in c.get("equipment", []) if re.fullmatch(r"P-\d{3}", e)})


PUMPS = pumps_from_corpus()
PUMP_SET = set(PUMPS)
PUMP_RANGE = f"{PUMPS[0]} to {PUMPS[-1]}"          # first and last tag in the data
_NUM = "zero one two three four five six seven eight nine ten eleven twelve".split()
PUMP_COUNT_WORD = _NUM[len(PUMPS)] if len(PUMPS) < len(_NUM) else str(len(PUMPS))


def pump_regex(pumps, hyphen_optional=True, word_bounds=True):
    """A tag pattern built from the data list, never a fixed range. Group 1 is the number."""
    nums = "|".join(re.escape(p.split("-", 1)[1]) for p in pumps)
    core = (r"P-?(" if hyphen_optional else r"P-(") + nums + ")"
    return re.compile((r"\b" + core + r"\b") if word_bounds else core, re.I)


PUMP_TAG_RX = pump_regex(PUMPS)                     # "P-103", "p103"
PUMP_TAG_STRICT_RX = pump_regex(PUMPS, hyphen_optional=False, word_bounds=False)   # "P-103" only, as agent.py had


def find_pump(text):
    m = PUMP_TAG_RX.search(text or "")
    return f"P-{m.group(1)}" if m else None


_INV_CACHE = {"mtime": None, "items": []}


def inventory():
    """inventory.json, re-read when the file changes (so a changed ETA is spoken without a restart)."""
    try:
        mt = INVENTORY_PATH.stat().st_mtime_ns
    except OSError:
        return []
    if _INV_CACHE["mtime"] != mt:
        _INV_CACHE.update(mtime=mt, items=json.loads(INVENTORY_PATH.read_text(encoding="utf-8")))
    return _INV_CACHE["items"]


def part_eta(part_no):
    """The ETA string for a part as the data file has it ('22 Dec 2026'), or None."""
    return next((p.get("eta") for p in inventory() if p.get("part_no") == part_no), None)


def public():
    """What the page needs (injected into index.html by app.py)."""
    return {"site": SITE, "unit": UNIT, "area": AREA, "bay": BAY, "supervisor": SUPERVISOR,
            "supervisor_role": SUPERVISOR_ROLE, "pumps": PUMPS,
            "stock": [{"part_no": p.get("part_no"), "stock": p.get("stock"), "eta": p.get("eta")} for p in inventory()]}
