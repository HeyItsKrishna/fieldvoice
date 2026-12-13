"""Speech-safe view of corpus chunks for Gemini Live.

The indexed corpus text (corpus.json / AlloyDB) is NOT changed: it keeps the
exact IDs, part codes and numbers, so retrieval, citations and the on-screen
evidence stay precise. This module builds a second, spoken view of each hit
that the Live model reads from, so it has no codes in front of it to recite.

  screen  <- hit["citation"], hit["text"]        (exact, unchanged)
  model   <- spoken_source(hit), spoken_text(hit) (plain words, codes removed)

Plant names and spare-part dates come from config.py / inventory.json through plant.py (fix 18): change the
data and the spoken text follows. OVERRIDES are a spoken rendering of specific retrieved chunks, never answers
on their own: a chunk is only spoken after search_knowledge has retrieved it.
"""
import re

import plant
from config import STORE_BAY, SUPERVISOR_NAME

# One plain-words name per document, used when the model names its source.
SOURCE_NAMES = {
    "FV-SOP-01": "the pump vibration SOP",
    "FV-SOP-02": "the motor bearing SOP",
    "FV-SOP-03": "the seal leak SOP",
    "FV-SOP-04": "the coupling alignment SOP",
    "FV-SOP-05": "the cavitation SOP",
    "FV-SOP-06": "the lubrication SOP",
    "FV-SOP-07": "the motor overheating SOP",
    "FV-SOP-08": "the strainer cleaning SOP",
    "FV-SOP-09": "the start-up after maintenance SOP",
    "FV-SOP-10": "the impeller SOP",
    "FV-TKT-087": "the P one-oh-one low-flow ticket from 12 November",
    "FV-TKT-093": "the P one-oh-four motor trip ticket from 15 November",
    "FV-TKT-098": "the P one-oh-three dry-run ticket from 21 November",
    "FV-TKT-101": "the P one-oh-three vibration ticket from 18 November",
    "FV-TKT-104": "the P one-oh-three seal leak ticket from 24 November",
    "FV-TKT-107": "the P one-oh-two milky oil ticket from 26 November",
    "FV-TKT-112": "the P one-oh-five vibration ticket from 28 November",
    "FV-TKT-115": "the open ticket on the P one-oh-six seal",
    "FV-SAF-01": "the lockout-tagout rule",
    "FV-SAF-02": "the leaking fluid safety note",
    "FV-SAF-03": "the rotating equipment safety note",
    "FV-SAF-04": "the noise safety note",
    "FV-MAN-01": "the P one-oh-three pump manual",
    "FV-MAN-02": "the M one-oh-three motor manual",
    "FV-INV-01": f"the {STORE_BAY} stock list",
}

# Part code -> what an engineer calls it, and how to read the code if asked.
PARTS = {
    # Bearing designations (6205, 6308) count as codes: the model only ever hears "the bearing".
    # Which bearing is which comes from the pump it fits. Exact numbers stay on screen.
    "BRG-6205-2RS": ("the bearing", "B R G, six two oh five, two R S"),
    "BRG-6308-2RS": ("the bearing", "B R G, six three oh eight, two R S"),
    "SEL-M45-CARB": ("the 45 millimetre seal", "S E L, M four five, C A R B"),
    "SEL-M55-CARB": ("the 55 millimetre seal", "S E L, M five five, C A R B"),
    "IMP-160-CI": ("the 160 millimetre impeller", "I M P, one six oh, C I"),
    "CPL-L110-RUB": ("the coupling spider", "C P L, L one one oh, R U B"),
    "OIL-VG46-20L": ("VG 46 oil", "O I L, V G four six, twenty L"),
}

# Sentences that were added to chunks only to help keyword retrieval. They
# repeat the line before them and sound robotic when spoken. They stay in
# the indexed text; they are only dropped from the spoken view.
FILLER = [
    r"Measure pump vibration on pump P-103 and all pumps P-101 to P-106 the same way\.",
    r"If pump vibration is high, check this limit first\.",
    r"The bearing part number for P-103 is BRG-6205-2RS\.",
    r"Lockout-Tagout \(LOTO\) is mandatory before any hands-on work(?: \(FV-SAF-01\))?\.",
    r"Lockout-Tagout \(LOTO\) is mandatory\.",
    r"A mechanical seal leak on pump P-103 must be treated as a stop if it is a steady stream\.",
    r"This is the seal leak fix for P-103\.",
    r"The torque for the gland bolts is 18 Nm, star pattern\.",
    r"Last time pump vibration was high on P-103, this is what fixed it\.",
    r"The bearing was worn and caused the high vibration\.",
    r"The last fix for P-103 high vibration was a bearing replacement, 6 hours\.",
    r"Seal leak fix for P-103\.",
    r"Dry run after suction tank low level\.",
    r"Vibration high on P-105\.",
    r"Do we have a 55 mm seal\? No — 0 in stock\.",
    r"The 55 mm mechanical seal for P-105 and P-106 is out of stock\.",
    r"Rated duty 40 cubic metres per hour at 32 metres head\.",
    r"Motor rating 30 kW for pump P-103\.",
    r"The plant floor is 85 dB noise — 85 dB\(A\) and above needs hearing protection\.",
    r"Low flow on P-101\.",
    r"Motor overheating trip on P-104\.",
    r"Pitting from cavitation is the usual reason to replace the impeller on P-103\.",
]
_FILLER_RE = [re.compile(p) for p in FILLER]

# Hand-written spoken versions for the chunks the six demo queries land on.
# Every fact here is in the chunk's indexed text; nothing is added.
OVERRIDES = {
    "FV-SOP-01-§2": "Under 4.5 millimetres per second is normal. 4.5 to 7.1 is watch. "
                    "7.1 to 11 means plan a shutdown within 72 hours. Above 11, stop the pump now "
                    f"and escalate to {SUPERVISOR_NAME}.",
    "FV-TKT-101-summary": "P one-oh-three was at 12.4 millimetres per second at the drive end, "
                          "rising over two days, and sounded rough.",
    "FV-TKT-101-diagnosis": "The drive-end bearing was worn.",
    "FV-TKT-101-fix": "The drive-end bearing was replaced and the pump realigned to 0.03 millimetres. "
                      "Vibration came down to 3.8. The job took about six hours.",
    "FV-TKT-101-note": "Bearing stock fell to six after this job.",
    "FV-SOP-02-§5": "Fit the right bearing for the pump with a heater or press: one size for P one-oh-one "
                    "to P one-oh-four, another for P one-oh-five and P one-oh-six. Pack it with Polyurea "
                    "grease, 30% fill.",
    "FV-MAN-02-bearings": "Bearings: the same bearing at both ends. Grease Polyurea, re-grease every "
                          "4,000 hours.",
    "FV-SOP-03-§1": "A drip is a warning. A steady stream is a stop: isolate the pump.",
    "FV-SOP-03-§4": "Check the seal faces. If they're scored or chipped, replace the seal. "
                    "Never re-face it on the floor.",
    "FV-SOP-03-§5": "Fit the 45 millimetre seal with the faces clean and dry and the spring seated. "
                    "Torque the gland bolts evenly to 18 newton metres in a star pattern.",
    "FV-TKT-104-fix": "The 45 millimetre seal was replaced, gland bolts torqued to 18 newton metres "
                      "in a star pattern, and there was no weeping after a 10-minute run. "
                      "It took about four hours.",
    "FV-TKT-104-note": "That seal failed six days after a dry run, so check for a dry run too.",
    "FV-TKT-115-summary": f"P one-oh-six needs a 55 millimetre seal and there are none in {STORE_BAY}.",
    # The delivery date is read from inventory.json each time (fix 18), so a changed ETA is spoken as changed.
    "FV-TKT-115-diagnosis": lambda: (f"The 55 millimetre seal is on order, due {d}." if (d := _seal55_due())
                                     else "The 55 millimetre seal is on order; no delivery date is set yet."),
    "FV-TKT-115-fix": lambda: ((f"Until it arrives on {d}, " if (d := _seal55_due()) else "Until it arrives, ")
                               + "run P one-oh-five as cover for P one-oh-six. "
                               "The supervisor has been told. Don't fit a 45 millimetre seal on P one-oh-six."),
}
_SEAL55 = "SEL-M55-CARB"          # the part FV-TKT-115 is waiting for (named in that ticket's corpus text)


def _seal55_due():
    eta = plant.part_eta(_SEAL55)
    return speak_date(eta) if eta else None

_DOC_REF = re.compile(r"FV-(?:SOP|TKT|SAF|MAN|INV)-\d+(?:\s*§\d+)?")
_PAREN_REF = re.compile(r"\s*\((?:see\s+)?(?:FV-[A-Z]{3}-\d+[^)]*)\)")
_LABEL = re.compile(r"^(Fix|Diagnosis|Note|Interim plan|Summary)\s*:\s*", re.I)
_LABEL_SAY = {"fix": "What fixed it: ", "diagnosis": "Cause: ", "note": "Note: ",
              "interim plan": "Interim plan: ", "summary": ""}
_TAG_RANGE = re.compile(r"\b([PM]-1\d\d)\s*[–-]\s*([PM]-1\d\d)\b")
_CODE_CLEANUP = [
    (re.compile(r"\s*\((?:BRG|SEL|IMP|CPL|OIL)-[A-Z0-9-]+\)"), ""),
    (re.compile(r"\((?:IMP-160-CI) on (P-10\d)\)"), r"on \1"),
    (re.compile(r"coupling spider CPL-L110-RUB"), "coupling spider"),
    (re.compile(r"IMP-160-CI, closed impeller 160 mm"), "the closed 160 millimetre impeller"),
    (re.compile(r"Impeller IMP-160-CI, closed, 160 mm"), "Impeller: closed, 160 millimetres"),
    (re.compile(r"6205 DE / 6205 NDE — BRG-6205-2RS"), "a 6205 at both ends"),
    (re.compile(r"Time to fix: (\d+) (?:hrs?|hours)"), r"It took about \1 hours"),
]
_TAG = re.compile(r"\b([PM])-1(0)([1-6])\b")
_DIGIT_WORD = {"0": "oh", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six"}

_UNITS = [
    (re.compile(r"(\d)\s*mm/s\b"), r"\1 millimetres per second"),
    (re.compile(r"\bmm/s\b"), "millimetres per second"),
    (re.compile(r"(\d) m head\b"), r"\1 metres of head"),
    (re.compile(r"drip/sec"), "drip a second"),
    (re.compile(r"(\d)\s*mm/100\s*mm\b"), r"\1 millimetres per 100 millimetres"),
    (re.compile(r"(\d)\s*mm\b"), r"\1 millimetres"),
    (re.compile(r"(\d)\s*Nm\b"), r"\1 newton metres"),
    (re.compile(r"(\d)\s*°C\b"), r"\1 degrees C"),
    (re.compile(r"(\d)\s*m³/hr\b"), r"\1 cubic metres an hour"),
    (re.compile(r"(\d)\s*hrs?\b"), r"\1 hours"),
    (re.compile(r"(\d)\s*min\b"), r"\1 minutes"),
    (re.compile(r"(\d)-min\b"), r"\1-minute"),
    (re.compile(r"(\d)\s*kW\b"), r"\1 kilowatts"),
    (re.compile(r"dB\(A\)"), "dB"),
    (re.compile(r"1×"), "one-X"),
    (re.compile(r"(\d)\s*[–-]\s*(\d)"), r"\1 to \2"),
]


_MONTHS = {"jan": "January", "feb": "February", "mar": "March", "apr": "April", "may": "May", "jun": "June",
           "jul": "July", "aug": "August", "sep": "September", "oct": "October", "nov": "November", "dec": "December"}
_ORD = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
        "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth",
        "nineteenth", "twentieth", "twenty-first", "twenty-second", "twenty-third", "twenty-fourth", "twenty-fifth",
        "twenty-sixth", "twenty-seventh", "twenty-eighth", "twenty-ninth", "thirtieth", "thirty-first"]
_DATE = re.compile(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?(?: (20\d\d))?\b")


def speak_date(text):
    """'22 Dec 2026' -> 'twenty-second December' (the year is implied in this prototype)."""
    def one(m):
        d = int(m.group(1))
        return f"{_ORD[d]} {_MONTHS[m.group(2).lower()]}" if 1 <= d <= 31 else m.group(0)
    return _DATE.sub(one, text or "")


def _say_tag(m):
    kind, a, b = m.group(1), m.group(2), m.group(3)
    word = "P" if kind == "P" else "M"
    return f"{word} one-{_DIGIT_WORD[a]}-{_DIGIT_WORD[b]}"


def spoken_source(hit):
    name = speak_date(SOURCE_NAMES.get(hit["doc_id"], "the plant documents"))
    sec = hit.get("section", "")
    if sec.startswith("§"):
        return f"{name}, step {sec[1:]}"
    return name


def _inventory_spoken():
    try:
        from tools import _load_inventory
        parts = _load_inventory()
    except Exception:
        return f"{STORE_BAY} stock list."
    bits = []
    for p in parts:
        name = PARTS.get(p["part_no"], (p["part"], ""))[0]
        n = "none" if p["stock"] == 0 else str(p["stock"])
        extra = f", due {speak_date(p['eta'])}" if p.get("eta") else ""
        fits = speakable(p["fits"]).replace("All pumps", "all pumps")
        bits.append(f"{name} for {fits}: {n} in {STORE_BAY}{extra}")
    out = "; ".join(bits) + "."
    return out[:1].upper() + out[1:]


def spoken_text(hit):
    """Plain-words version of one chunk for the Live model to read from."""
    if hit.get("chunk_id") in OVERRIDES:
        o = OVERRIDES[hit["chunk_id"]]
        return o() if callable(o) else o
    if hit.get("doc_id") == "FV-INV-01":
        return _inventory_spoken()
    t = hit["text"]
    for rx in _FILLER_RE:
        t = rx.sub("", t)
    prefix = ""
    m = _LABEL.match(t.strip())
    if m:
        prefix = _LABEL_SAY.get(m.group(1).lower(), "")
        t = t.strip()[m.end():]
    for rx, rep in _CODE_CLEANUP:
        t = rx.sub(rep, t)
    t = _TAG_RANGE.sub(r"\1 to \2", t)
    t = _PAREN_REF.sub("", t)
    t = _DOC_REF.sub(lambda m: SOURCE_NAMES.get(m.group(0).split()[0], "another document"), t)
    for code, (name, _) in PARTS.items():
        t = t.replace(code, name)
    t = re.sub(r"(the \d+ millimetre seal), a \d+ millimetres? mechanical seal", r"\1", t)
    t = re.sub(r"(the \d+ millimetre seal) \d+ mm mechanical seal", r"\1", t)
    t = re.sub(r"\bthe (the )", r"\1", t)
    t = speak_date(t)
    for rx, rep in _UNITS:
        t = rx.sub(rep, t)
    t = _TAG.sub(_say_tag, t)
    t = re.sub(r"\b(?:the )?(?:6205|6308)\b ?", "", t)              # never a bearing designation
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = t[:1].upper() + t[1:]
    return prefix + t


def parts_in(text):
    """Part codes present in a chunk, so the model can read one if asked."""
    out = []
    for code, (name, spell) in PARTS.items():
        if code in text:
            out.append({"name": name, "code": code, "read_code_as": spell})
    return out


HANDS_ON_DOCS = {"FV-SOP-02", "FV-SOP-03", "FV-SOP-04", "FV-SOP-08", "FV-SOP-10", "FV-SAF-01"}


def needs_loto(hits):
    return any(h["doc_id"] in HANDS_ON_DOCS or "LOTO" in h.get("text", "") for h in hits)


def speakable(text):
    """Units and pump tags only, for short strings like 'fits P-101–P-104 motors'."""
    t = _TAG_RANGE.sub(r"\1 to \2", text or "")
    for rx, rep in _UNITS:
        t = rx.sub(rep, t)
    return _TAG.sub(_say_tag, t)


def say_tag(tag):
    return _TAG.sub(_say_tag, tag or "")


# =====================================================================================================
# Screen form (fix 24): codes on screen, plain words spoken. The inverse of the spoken forms above, applied on the
# server to anything the model or a spoken string puts on screen (Kore's transcript, tool-call text, checklist
# lines in text mode). What Kore hears and says is never changed.
# =====================================================================================================
_L = r"[\wऀ-ॿఀ-౿]"                    # a letter in English, Hindi or Telugu (re's \b misses marks)
_B, _E = rf"(?<!{_L})", rf"(?!{_L})"
_DIG = {"zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9,
        "ज़ीरो": 0, "जीरो": 0, "ओ": 0, "ओह": 0, "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फ़ोर": 4, "फाइव": 5, "फ़ाइव": 5,
        "सिक्स": 6, "सेवन": 7, "एट": 8, "नाइन": 9,
        "జీరో": 0, "ఓ": 0, "వన్": 1, "టూ": 2, "త్రీ": 3, "ఫోర్": 4, "ఫైవ్": 5, "సిక్స్": 6, "సెవెన్": 7, "ఎయిట్": 8,
        "నైన్": 9}
_TEEN = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_alt = lambda words: "|".join(sorted(map(re.escape, words), key=len, reverse=True))
_DW = _alt(_DIG)
_ONE, _OH = _alt([w for w, v in _DIG.items() if v == 1]), _alt([w for w, v in _DIG.items() if v == 0])
_PUMPD = _alt([w for w, v in _DIG.items() if 1 <= v <= 6])
_P, _M = _alt(["P", "पी", "పి", "పీ"]), _alt(["M", "एम", "ఎం"])
_MOTOR = _alt(["motor", "मोटर", "మోటార్", "మోటర్"])
_SEP = r"[\s-]+"
# "P one-oh-four", "motor M one-oh-four", "पी वन-ओ-फोर", bare "one-oh-four" (a pump in this plant)
_SPOKEN_TAG = re.compile(rf"{_B}(?:(?P<motor>{_MOTOR})\s+)?(?:(?P<kind>{_P}|{_M})[\s-]*)?(?P<a>{_ONE}){_SEP}"
                         rf"(?P<b>{_OH}){_SEP}(?P<c>{_PUMPD}){_E}", re.I)
_SPOKEN_CODE = re.compile(rf"{_B}(?P<kind>tickets?|TKT|T K T|टिकट|టికెట్|SOP|S O P|escalation|ESC|E S C)\s+"
                          rf"(?:number\s+)?(?P<num>(?:{_DW})(?:{_SEP}(?:{_DW})){{1,2}}){_E}", re.I)
_CODE_PREFIX = {"tkt": ("FV-TKT-", 3), "sop": ("FV-SOP-", 2), "esc": ("FV-ESC-", 3)}
_NUM_START = _alt(list(_TEEN) + list(_TENS) + [w for w, v in _DIG.items() if w.isascii() and w != "oh"]) + r"|a(?=[\s-]+hundred)"
_NUM_MORE = _alt(list(_TEEN) + list(_TENS) + [w for w in _DIG if w.isascii()] + ["hundred", "and", "point"])
_UNIT_SCREEN = [  # spoken unit -> the corpus's own symbol
    (r"millimet(?:re|er)s?\s+(?:per|a)\s+second", "mm/s"), (r"millimet(?:re|er)s?", "mm"),
    (r"newton[\s-]+met(?:re|er)s?", "Nm"), (r"degrees?\s+(?:celsius|C)", "°C"),
    (r"cubic\s+met(?:re|er)s?\s+(?:an|per)\s+hour", "m³/hr"), (r"kilowatts?", "kW"), (r"decibels?", "dB"),
    (r"मिलीमीटर|మిల్లీమీటర్", "mm"), (r"न्यूटन\s*मीटर|న్యూటన్\s*మీటర్", "Nm"),
]
_UNIT_RX = "|".join(f"(?:{u})" for u, _ in _UNIT_SCREEN)
_SPOKEN_QTY = re.compile(rf"{_B}(?P<n>\d+(?:\.\d+)?|(?:{_NUM_START})(?:{_SEP}(?:{_NUM_MORE}))*)\s*(?P<u>{_UNIT_RX}){_E}", re.I)


def _digits(words):
    out = []
    for w in re.split(_SEP, words.strip()):
        v = _DIG.get(w.lower(), _DIG.get(w))
        if v is None:
            return None
        out.append(str(v))
    return "".join(out)


def _words_to_number(text):
    """'forty-five' -> '45', 'twelve point four' -> '12.4', 'one hundred and sixty' -> '160'; None if not a number."""
    words = [w.lower() for w in re.split(_SEP, text.strip()) if w]
    if len(words) > 1 and words[0] == "a" and words[1] == "hundred":
        words[0] = "one"                                       # "a hundred and sixty"
    if "point" in words:
        i = words.index("point")
        whole, frac = _words_to_number(" ".join(words[:i])) if i else "0", _digits(" ".join(words[i + 1:]))
        return f"{whole}.{frac}" if whole is not None and frac else None
    total, cur, last = 0, 0, None
    for w in words:
        if w == "and":
            if last != "hundred":
                return None
            continue
        if w == "hundred":
            if last in (None, "hundred"):
                return None
            cur, last = cur * 100, "hundred"
            continue
        v = _TEEN.get(w, _TENS.get(w, _DIG.get(w)))
        if v is None or w == "oh":
            return None
        kind = "tens" if w in _TENS else "unit"
        if last == "unit" or last == "teen" or (last == "tens" and kind == "tens"):
            return None                                        # "one two", "forty fifty": not one number
        cur, last = cur + v, ("teen" if w in _TEEN else kind)
    return str(total + cur) if last else None


def _screen_tag(m):
    kind = (m.group("kind") or "").strip()
    letter = "M" if (kind and re.fullmatch(_M, kind, re.I)) or (m.group("motor") and not kind) else "P"
    tag = f"{letter}-1{_DIG.get(m.group('b').lower(), _DIG.get(m.group('b')))}{_DIG.get(m.group('c').lower(), _DIG.get(m.group('c')))}"
    return (m.group("motor") + " " if m.group("motor") else "") + tag


def _screen_code(m):
    kind = m.group("kind").lower().replace(" ", "")
    key = "tkt" if kind.startswith(("ticket", "tkt", "टिकट", "టికెట్")) else "sop" if kind == "sop" else "esc"
    num = _digits(m.group("num"))
    if num is None:
        return m.group(0)
    prefix, width = _CODE_PREFIX[key]
    return prefix + num.zfill(width)


def _screen_qty(m):
    n, lead = m.group("n"), ""
    num = n if n[0].isdigit() else _words_to_number(n)
    if num is None and not n[0].isdigit():                   # "three forty-five millimetre": the number is the tail
        words = list(re.finditer(r"[^\s-]+", n))
        for w in words[1:]:
            num = _words_to_number(n[w.start():])
            if num is not None:
                lead = n[:w.start()]
                break
    if num is None:
        return m.group(0)
    for u, sym in _UNIT_SCREEN:
        if re.fullmatch(u, m.group("u"), re.I):
            return f"{lead}{num} {sym}"
    return m.group(0)


def screen_text(text):
    """Spoken form -> screen form: 'P one-oh-four' -> 'P-104', 'eighteen newton metres' -> '18 Nm',
    'ticket one-one-six' -> 'FV-TKT-116'. Text already in screen form is returned unchanged."""
    if not text:
        return text or ""
    t = _SPOKEN_CODE.sub(_screen_code, text)
    t = _SPOKEN_TAG.sub(_screen_tag, t)
    return _SPOKEN_QTY.sub(_screen_qty, t)


_VOCAB = {w.lower() for w in list(_DIG) + list(_TEEN) + list(_TENS)} | {
    "hundred", "and", "point", "p", "m", "motor", "ticket", "tickets", "tkt", "t", "k", "sop", "s", "o", "escalation",
    "esc", "e", "c", "number", "per", "a", "an", "second", "hour", "cubic", "newton", "degree", "degrees", "celsius",
    "millimetre", "millimetres", "millimeter", "millimeters", "metre", "metres", "meter", "meters", "kilowatt",
    "kilowatts", "decibel", "decibels", "पी", "एम", "मोटर", "टिकट", "मिलीमीटर", "न्यूटन", "मीटर", "పి", "పీ", "ఎం",
    "మోటార్", "మోటర్", "టికెట్", "మిల్లీమీటర్", "న్యూటన్", "మీటర్"}
_TOKEN = re.compile(rf"{_L}+(?:\.\d+)?|[^\wऀ-ॿఀ-౿]+")


class ScreenStream:
    """Streaming screen_text for a transcript that arrives in fragments: a code can be split across fragments
    ('P one-' + 'oh-four'), so a trailing run that could still be part of one is held back until the next
    fragment or the end of the turn. Everything else goes out at once."""

    def __init__(self):
        self.raw = ""

    def feed(self, text, final=False):
        self.raw += text or ""
        if final:
            return self.flush()
        toks = [(m.start(), m.group(0)) for m in _TOKEN.finditer(self.raw)]
        cut = len(self.raw)
        i = len(toks) - 1
        if i >= 0 and re.fullmatch(f"{_L}+(?:\\.\\d+)?", toks[i][1]):
            cut = toks[i][0]                                   # the last word may be cut off mid-word: hold it
            i -= 1
        while i >= 0:
            start, tok = toks[i]
            if re.fullmatch(r"[\s-]+", tok) or tok.lower() in _VOCAB or tok.replace(".", "").isdigit():
                if not re.fullmatch(r"[\s-]+", tok):
                    cut = start                                # a trailing code word: hold it and what follows
                i -= 1
                continue
            break
        out, self.raw = self.raw[:cut], self.raw[cut:]
        return screen_text(out)

    def flush(self):
        out, self.raw = self.raw, ""
        return screen_text(out)
