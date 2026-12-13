
INVENTORY = [
    {"part_no": "BRG-6205-2RS", "part": "Deep-groove ball bearing 6205", "fits": "P-101–P-104 motors", "equipment": ["P-101", "P-102", "P-103", "P-104"], "stock": 6, "unit": "pcs", "reorder_level": 2, "status": "in stock", "eta": None},
    {"part_no": "BRG-6308-2RS", "part": "Deep-groove ball bearing 6308", "fits": "P-105–P-106 motors", "equipment": ["P-105", "P-106"], "stock": 2, "unit": "pcs", "reorder_level": 2, "status": "in stock — at reorder level", "eta": None},
    {"part_no": "SEL-M45-CARB", "part": "Mechanical seal, 45 mm", "fits": "P-103, P-104", "equipment": ["P-103", "P-104"], "stock": 3, "unit": "pcs", "reorder_level": 1, "status": "in stock", "eta": None},
    {"part_no": "SEL-M55-CARB", "part": "Mechanical seal, 55 mm", "fits": "P-105, P-106", "equipment": ["P-105", "P-106"], "stock": 0, "unit": "pcs", "reorder_level": 1, "status": "out of stock — on order", "eta": "22 Dec 2026"},
    {"part_no": "IMP-160-CI", "part": "Impeller, closed, 160 mm", "fits": "P-103", "equipment": ["P-103"], "stock": 1, "unit": "pcs", "reorder_level": 1, "status": "in stock — at reorder level", "eta": None},
    {"part_no": "CPL-L110-RUB", "part": "Coupling spider, L-110", "fits": "P-101–P-106", "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"], "stock": 12, "unit": "pcs", "reorder_level": 4, "status": "in stock", "eta": None},
    {"part_no": "OIL-VG46-20L", "part": "ISO VG 46 turbine oil, 20 L", "fits": "All pumps", "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"], "stock": 8, "unit": "drums", "reorder_level": 3, "status": "in stock", "eta": None},
]


DOCS = [
    {
        "doc_id": "FV-SOP-01", "type": "SOP",
        "title": "Centrifugal pump high-vibration diagnosis (P-101–P-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 2.1, 14 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Measure vibration at drive-end and non-drive-end bearing housings with the handheld meter; record mm/s RMS. Measure pump vibration on pump P-103 and all pumps P-101 to P-106 the same way."},
            {"label": "§2", "text": "Vibration limits: normal below 4.5 mm/s; 4.5–7.1 mm/s watch; 7.1–11.0 mm/s plan shutdown within 72 hrs; above 11.0 mm/s stop the pump now and escalate to R. Sharma. If pump vibration is high, check this limit first."},
            {"label": "§3", "text": "If vibration is highest at 1× running speed, suspect imbalance or misalignment — check coupling (FV-SOP-04)."},
            {"label": "§4", "text": "If vibration is highest at bearing frequencies with a rising trend, suspect bearing wear — check temperature and noise, then FV-SOP-02 for motor bearing inspection and replacement."},
            {"label": "§5", "text": "If vibration appeared suddenly after a flow change, suspect cavitation — check suction pressure (FV-SOP-05)."},
            {"label": "§6", "text": "Never run a pump above 11.0 mm/s to 'finish the batch'. Log every reading in the ticket."},
        ],
    },
    {
        "doc_id": "FV-SOP-02", "type": "SOP",
        "title": "Motor bearing inspection and replacement (M-101–M-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.4, 02 Nov 2026",
        "sections": [
            {"label": "§1", "text": "LOTO the pump and motor; confirm zero energy. Lockout-Tagout (LOTO) is mandatory before any hands-on work (FV-SAF-01)."},
            {"label": "§2", "text": "Remove coupling guard and coupling spider; mark alignment before disturbing it."},
            {"label": "§3", "text": "Pull the bearing with a puller on the inner race only — never hammer it off."},
            {"label": "§4", "text": "Check the shaft for scoring; if scored more than 0.05 mm, escalate — do not fit a new bearing on a damaged shaft."},
            {"label": "§5", "text": "Fit BRG-6205-2RS (P-101–P-104) or BRG-6308-2RS (P-105–P-106) with a heater or press; pack with Polyurea grease, 30% fill. The bearing part number for P-103 is BRG-6205-2RS."},
            {"label": "§6", "text": "Realign to less than 0.05 mm (FV-SOP-04), run 15 min, re-measure vibration — must be below 4.5 mm/s before handover."},
            {"label": "§7", "text": "Update the ticket with the bearing part number and the before/after vibration readings."},
        ],
    },
    {
        "doc_id": "FV-SOP-03", "type": "SOP",
        "title": "Mechanical seal leak: inspect, contain, replace (P-103, P-104)",
        "equipment": ["P-103", "P-104"],
        "rev": "Rev 2.0, 20 Nov 2026",
        "sections": [
            {"label": "§1", "text": "A drip is a warning; a steady stream is a stop — isolate the pump. A mechanical seal leak on pump P-103 must be treated as a stop if it is a steady stream."},
            {"label": "§2", "text": "Contain the leak with the drip tray; check whether the fluid is hazardous (see FV-SAF-02)."},
            {"label": "§3", "text": "LOTO, drain and flush the casing before opening. Lockout-Tagout (LOTO) is mandatory before any hands-on work."},
            {"label": "§4", "text": "Inspect seal faces: scoring or chipping means replace the mechanical seal, never re-face it on the floor. This is the seal leak fix for P-103."},
            {"label": "§5", "text": "Fit SEL-M45-CARB, a 45 mm mechanical seal, faces clean and dry, spring seated; torque gland bolts evenly to 18 Nm in a star pattern. The torque for the gland bolts is 18 Nm, star pattern."},
            {"label": "§6", "text": "Refill, vent air, run 10 min and check for weeping at the gland."},
            {"label": "§7", "text": "If the seal fails again within 7 days, escalate — the cause is usually shaft runout or dry running."},
        ],
    },
    {
        "doc_id": "FV-SOP-04", "type": "SOP",
        "title": "Pump–motor coupling alignment (P-101–P-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.2, 28 Oct 2026",
        "sections": [
            {"label": "§1", "text": "LOTO; remove the guard. Lockout-Tagout (LOTO) is mandatory before any hands-on work."},
            {"label": "§2", "text": "Check the coupling spider CPL-L110-RUB for cracks or missing lobes — replace if damaged."},
            {"label": "§3", "text": "Dial-indicator check: parallel offset less than 0.05 mm, angular less than 0.05 mm/100 mm."},
            {"label": "§4", "text": "Shim the motor feet; re-torque hold-down bolts to 45 Nm."},
            {"label": "§5", "text": "Re-check after torquing — bolting down moves the motor."},
            {"label": "§6", "text": "Run and re-measure vibration (FV-SOP-01); alignment drift after a hot run means a soft-foot or pipe-strain problem — escalate."},
        ],
    },
    {
        "doc_id": "FV-SOP-05", "type": "SOP",
        "title": "Cavitation: recognise, confirm, fix (P-101–P-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.1, 09 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Symptoms: rattling like gravel, vibration that rises with flow, pitting on the impeller."},
            {"label": "§2", "text": "Check suction pressure and NPSH available; if suction strainer differential is above 0.5 bar, clean the strainer first (FV-SOP-08)."},
            {"label": "§3", "text": "Reduce flow to 80% and see if the noise falls — if it does, cavitation is confirmed."},
            {"label": "§4", "text": "Fix order: clean strainer, check suction valve fully open, check liquid level in the suction tank; if still cavitating, escalate; do not throttle the discharge to mask it for a full shift."},
            {"label": "§5", "text": "After a cavitation event, inspect the impeller (IMP-160-CI on P-103) for pitting."},
        ],
    },
    {
        "doc_id": "FV-SOP-06", "type": "SOP",
        "title": "Lubrication: oil level, top-up and change (all pumps)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.3, 17 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Check the sight glass daily: oil between the two marks, clear amber — milky oil means water ingress, escalate."},
            {"label": "§2", "text": "Top up with ISO VG 46 only (OIL-VG46-20L); never mix grades."},
            {"label": "§3", "text": "Change oil every 6 months or 4,000 running hours, whichever is first; log the date on the pump card."},
            {"label": "§4", "text": "Overfilling is as bad as low oil — it churns, overheats and throws oil past the seals."},
            {"label": "§5", "text": "A sudden oil-level drop with no visible leak means a seal failure — see FV-SOP-03."},
        ],
    },
    {
        "doc_id": "FV-TKT-101", "type": "TICKET",
        "title": "P-103 vibration 12.4 mm/s, bearing replaced (closed)",
        "equipment": ["P-103"],
        "rev": "Raised 18 Nov 2026, closed 19 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Pump P-103 vibration high: vibration 12.4 mm/s at drive-end, rising over 2 days; noise described as 'rough'. Last time pump vibration was high on P-103, this is what fixed it."},
            {"label": "diagnosis", "text": "Diagnosis: drive-end bearing worn (FV-SOP-01 §4 to FV-SOP-02). The bearing was worn and caused the high vibration."},
            {"label": "fix", "text": "Fix: BRG-6205-2RS bearing fitted, realigned to 0.03 mm, vibration after fix 3.8 mm/s. Time to fix: 6 hrs. The last fix for P-103 high vibration was a bearing replacement, 6 hours."},
            {"label": "note", "text": "Note: stock of BRG-6205-2RS fell to 6 after this job."},
        ],
    },
    {
        "doc_id": "FV-TKT-104", "type": "TICKET",
        "title": "P-103 seal leak, steady stream (closed)",
        "equipment": ["P-103"],
        "rev": "Raised 24 Nov 2026, closed 25 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Pump P-103 mechanical seal leak: steady leak at the gland, about 1 drip/sec rising to a stream. Seal leak fix for P-103."},
            {"label": "diagnosis", "text": "Diagnosis: mechanical seal faces scored (FV-SOP-03 §4)."},
            {"label": "fix", "text": "Fix: SEL-M45-CARB 45 mm mechanical seal fitted, gland bolts torqued 18 Nm star pattern, no weeping after 10-min run. Time to fix: 4 hrs."},
            {"label": "note", "text": "Note: seal failed 6 days after a dry-run event — check FV-TKT-098."},
        ],
    },
    {
        "doc_id": "FV-TKT-098", "type": "TICKET",
        "title": "P-103 dry run after suction tank low level (closed)",
        "equipment": ["P-103"],
        "rev": "Raised 21 Nov 2026, closed 21 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Pump P-103 ran dry for about 4 min, noise then seal weep. Dry run after suction tank low level."},
            {"label": "diagnosis", "text": "Diagnosis: suction tank level switch failed; seal faces scored by dry running (FV-SOP-05 §4, FV-SOP-03 §7)."},
            {"label": "fix", "text": "Fix: level switch replaced, seal monitored; full seal replacement followed on 24 Nov (FV-TKT-104). Lesson: a dry run always means a seal check within 48 hrs."},
        ],
    },
    {
        "doc_id": "FV-TKT-112", "type": "TICKET",
        "title": "P-105 vibration 8.2 mm/s, coupling spider cracked (closed)",
        "equipment": ["P-105"],
        "rev": "Raised 28 Nov 2026, closed 29 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Pump P-105 vibration 8.2 mm/s, worst at 1× speed. Vibration high on P-105."},
            {"label": "diagnosis", "text": "Diagnosis: coupling spider CPL-L110-RUB cracked (FV-SOP-04 §2)."},
            {"label": "fix", "text": "Fix: coupling spider replaced, realigned to 0.04 mm, vibration after fix 4.1 mm/s. Time to fix: 3 hrs."},
        ],
    },
    {
        "doc_id": "FV-SAF-01", "type": "SAFETY",
        "title": "Lockout-Tagout before hands-on pump work (mandatory)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 3.0",
        "sections": [
            {"label": "§1", "text": "Isolate the pump electrically and the suction/discharge valves; lock and tag both; test-start to prove zero energy; only the person who locked it removes the lock. Lockout-Tagout (LOTO) is mandatory."},
            {"label": "§2", "text": "No LOTO, no hands-on work — no exceptions for 'quick' jobs."},
        ],
    },
    {
        "doc_id": "FV-SAF-02", "type": "SAFETY",
        "title": "Leaking fluid: contain first, identify second",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.0",
        "sections": [
            {"label": "§1", "text": "Drip tray under the leak before anything else. Identify the fluid from the line label; if the label is missing or the fluid is unknown, stop and escalate to R. Sharma — do not touch it."},
            {"label": "§2", "text": "PPE: gloves and goggles minimum; face shield for a spray leak."},
        ],
    },
]


DOCS += [
    {
        "doc_id": "FV-SOP-07", "type": "SOP",
        "title": "Motor overheating: diagnose and protect (M-101–M-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.1, 05 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Motor overheating: check the cooling fan first — a fan blocked with dust or a failed fan is the commonest cause. Check ambient temperature around the motor and whether the pump is overloaded."},
            {"label": "§2", "text": "Check the overload relay setting against the motor nameplate (M-103 is 30 kW, see FV-MAN-02). A relay set too low trips early; a relay set too high lets the motor cook — do not change the setting without the supervisor."},
            {"label": "§3", "text": "Winding temperature trip is above 85 °C winding temperature. If the motor has tripped on temperature, let it cool, find the cause, and do not restart it repeatedly to 'test' it."},
            {"label": "§4", "text": "Check for a hot bearing as well — a hot motor with a hot bearing points to bearing failure (FV-SOP-02), not to the fan. Log the winding temperature and the fan condition in the ticket."},
            {"label": "§5", "text": "If the motor trips again after the fan is cleaned and the relay is checked, escalate to R. Sharma — do not keep resetting the trip."},
        ],
    },
    {
        "doc_id": "FV-SOP-08", "type": "SOP",
        "title": "Suction strainer cleaning (P-101–P-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.0, 10 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Suction strainer cleaning is triggered when the strainer differential is above 0.5 bar, or when flow is low with no other cause (see FV-TKT-087, differential 0.8 bar)."},
            {"label": "§2", "text": "Isolate the pump and drain the strainer housing. LOTO the pump before opening the strainer (FV-SAF-01)."},
            {"label": "§3", "text": "Remove the basket, clean it, and inspect it for damage or holes — a damaged basket lets debris through to the impeller."},
            {"label": "§4", "text": "Refit the basket with a new gasket; never reuse a crushed gasket. Reopen the suction valve slowly and check for leaks."},
            {"label": "§5", "text": "Log the differential before and after cleaning in the ticket. If the differential stays high after cleaning, escalate — the blockage may be downstream."},
        ],
    },
    {
        "doc_id": "FV-SOP-09", "type": "SOP",
        "title": "Pump start-up after maintenance (P-101–P-106)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.2, 18 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Before start-up after maintenance, check that all guards are on (FV-SAF-03), LOTO is removed only by the person who locked it, and no tools are left in the pump."},
            {"label": "§2", "text": "Vent air from the casing, check rotation direction, and confirm the suction valve is open."},
            {"label": "§3", "text": "Start the pump, open the discharge valve slowly, and watch pressure and vibration as the pump comes up to speed."},
            {"label": "§4", "text": "Log the first vibration reading after start-up in the ticket — it must be below 4.5 mm/s (FV-SOP-01 §2) before handover."},
            {"label": "§5", "text": "If vibration, noise or a leak appears on start-up, stop the pump and escalate — do not run it to 'see if it settles'."},
        ],
    },
    {
        "doc_id": "FV-SOP-10", "type": "SOP",
        "title": "Impeller inspection and replacement (P-103)",
        "equipment": ["P-103"],
        "rev": "Rev 1.0, 22 Nov 2026",
        "sections": [
            {"label": "§1", "text": "Inspect the impeller for pitting after any cavitation event (FV-SOP-05 §5). Pitting from cavitation is the usual reason to replace the impeller on P-103."},
            {"label": "§2", "text": "LOTO the pump, drain the casing, and remove the impeller with the correct puller — never lever it off with a screwdriver."},
            {"label": "§3", "text": "Replace with IMP-160-CI, closed impeller 160 mm, for P-103. Check the stock in Bay 3 first — there is 1 in stock (IMP-160-CI)."},
            {"label": "§4", "text": "Check clearances against FV-MAN-01 after fitting: wear-ring clearance out of tolerance causes low flow and must be corrected, not ignored."},
            {"label": "§5", "text": "Run the pump and re-measure vibration (FV-SOP-01). Log the impeller part number and the before/after vibration readings in the ticket."},
        ],
    },
    {
        "doc_id": "FV-TKT-087", "type": "TICKET",
        "title": "P-101 low flow, strainer blocked (closed)",
        "equipment": ["P-101"],
        "rev": "Raised 12 Nov 2026, closed 12 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Pump P-101 low flow: flow dropped with no change in demand. Low flow on P-101."},
            {"label": "diagnosis", "text": "Diagnosis: suction strainer blocked; strainer differential was 0.8 bar, above the 0.5 bar trigger in FV-SOP-08 §1."},
            {"label": "fix", "text": "Fix: strainer cleaned following FV-SOP-08, flow restored. Time to fix: 2 hrs."},
        ],
    },
    {
        "doc_id": "FV-TKT-093", "type": "TICKET",
        "title": "P-104 motor tripped on overload (closed)",
        "equipment": ["P-104"],
        "rev": "Raised 15 Nov 2026, closed 15 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Motor M-104 tripped on overload. Motor overheating trip on P-104."},
            {"label": "diagnosis", "text": "Diagnosis: cooling fan blocked with dust (FV-SOP-07 §1); overload relay itself was correctly set."},
            {"label": "fix", "text": "Fix: cooling fan cleaned, relay reset, motor restarted and monitored. No re-trip in 7 days. Time to fix: 2 hrs."},
        ],
    },
    {
        "doc_id": "FV-TKT-107", "type": "TICKET",
        "title": "P-102 oil milky, water ingress (closed)",
        "equipment": ["P-102"],
        "rev": "Raised 26 Nov 2026, closed 26 Nov 2026",
        "sections": [
            {"label": "summary", "text": "Pump P-102 oil milky in the sight glass — milky oil means water ingress (FV-SOP-06 §1)."},
            {"label": "diagnosis", "text": "Diagnosis: water ingress through a leaking gland seal; oil was contaminated and had to be changed."},
            {"label": "fix", "text": "Fix: seal replaced (FV-SOP-03) and oil changed to ISO VG 46 (OIL-VG46-20L). Source was a leaking gland. Time to fix: 3 hrs."},
        ],
    },
    {
        "doc_id": "FV-TKT-115", "type": "TICKET",
        "title": "P-106 seal 55 mm out of stock (open)",
        "equipment": ["P-106", "P-105"],
        "rev": "Raised 1 Dec 2026, open",
        "sections": [
            {"label": "summary", "text": "Pump P-106 needs a 55 mm mechanical seal, SEL-M55-CARB, but there are 0 in stock in Bay 3 — the 55 mm seal is out of stock. Do we have a 55 mm seal? No — 0 in stock."},
            {"label": "diagnosis", "text": "Diagnosis: SEL-M55-CARB stock is 0, on order with ETA 22 Dec 2026. The 55 mm mechanical seal for P-105 and P-106 is out of stock."},
            {"label": "fix", "text": "Interim plan: run P-105 as cover for P-106 until the 55 mm seal arrives on 22 Dec. Escalation to R. Sharma logged. No seal can be fitted until stock arrives — do not fit a 45 mm seal on P-106."},
        ],
    },
    {
        "doc_id": "FV-MAN-01", "type": "MANUAL",
        "title": "Pump P-103 manufacturer manual excerpt",
        "equipment": ["P-103"],
        "rev": "Manufacturer manual, P-103",
        "sections": [
            {"label": "duty", "text": "Pump P-103 rated duty: 40 m³/hr at 32 m head, 2,900 rpm. Rated duty 40 cubic metres per hour at 32 metres head."},
            {"label": "limits", "text": "Maximum casing temperature 90 °C. Seal flush Plan 11. Impeller IMP-160-CI, closed, 160 mm."},
            {"label": "note", "text": "Operating outside the rated duty for long periods causes cavitation and impeller pitting (FV-SOP-05, FV-SOP-10)."},
        ],
    },
    {
        "doc_id": "FV-MAN-02", "type": "MANUAL",
        "title": "Motor M-103 manual excerpt",
        "equipment": ["P-103"],
        "rev": "Manufacturer manual, M-103",
        "sections": [
            {"label": "rating", "text": "Motor M-103: 30 kW, IP55, Class F insulation. Motor rating 30 kW for pump P-103."},
            {"label": "bearings", "text": "Bearings: 6205 DE / 6205 NDE — BRG-6205-2RS. Grease Polyurea, re-grease every 4,000 hrs (FV-SOP-02 §5, FV-SOP-06 §3)."},
        ],
    },
    {
        "doc_id": "FV-SAF-03", "type": "SAFETY",
        "title": "Working near rotating equipment",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.0",
        "sections": [
            {"label": "§1", "text": "Guards on before start. Never run a pump with the coupling guard removed."},
            {"label": "§2", "text": "No loose clothing, long hair tied back. Stop-work authority: anyone on the floor can stop the job if it looks unsafe."},
        ],
    },
    {
        "doc_id": "FV-SAF-04", "type": "SAFETY",
        "title": "Noise: hearing protection above 85 dB(A)",
        "equipment": ["P-101", "P-102", "P-103", "P-104", "P-105", "P-106"],
        "rev": "Rev 1.0",
        "sections": [
            {"label": "§1", "text": "Hearing protection is mandatory above 85 dB(A) on the Unit 2 floor. The plant floor is 85 dB noise — 85 dB(A) and above needs hearing protection."},
            {"label": "§2", "text": "Push-to-talk voice input is the fallback when speech is drowned out by 85 dB plant noise; use the text fallback if voice is not understood after two tries."},
        ],
    },
]

QUERY_BANK = [
    {"id": "Q1", "query": "Pump P-103 vibration is high, what do I do?", "expected_doc_ids": ["FV-SOP-01", "FV-TKT-101"], "expected_answer": "FV-SOP-01 §2 limits + FV-TKT-101 last fix"},
    {"id": "Q2", "query": "Hyderabad plant mein pump vibration high hai, last time kya fix hua tha?", "expected_doc_ids": ["FV-TKT-101", "FV-SOP-01"], "expected_answer": "FV-TKT-101 bearing, 6 hrs + FV-SOP-01"},
    {"id": "Q3", "query": "Is there a seal leak fix for P-103?", "expected_doc_ids": ["FV-SOP-03", "FV-TKT-104"], "expected_answer": "FV-SOP-03 + FV-TKT-104"},
    {"id": "Q4", "query": "Do we have a 45 mm mechanical seal in stock?", "expected_doc_ids": ["FV-SOP-03", "FV-INV-01"], "expected_answer": "SEL-M45-CARB, 3 in Bay 3"},
    {"id": "Q5", "query": "Do we have a 55 mm seal?", "expected_doc_ids": ["FV-TKT-115", "FV-INV-01"], "expected_answer": "SEL-M55-CARB, 0 in stock, ETA 22 Dec — escalate / use P-105 as cover (FV-TKT-115)"},
    {"id": "Q6", "query": "What is the torque for the gland bolts?", "expected_doc_ids": ["FV-SOP-03"], "expected_answer": "FV-SOP-03 §5, 18 Nm star pattern"},
]
