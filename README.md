# FieldVoice — hands-free voice agent for plant maintenance engineers (v0.3.11)

A field engineer at Hyderabad Plant, Unit 2 asks out loud — in English, Hindi or Telugu — and
FieldVoice answers in natural speech, only from the plant's SOPs, manuals and past tickets, with the
citation on screen. It raises tickets and escalations only after a human confirms, walks the engineer
through an SOP one step at a time with a lockout-tagout gate, and writes an English shift handover log.

**Live demo:** https://fieldvoice-129030388134.asia-southeast1.run.app
(Cloud Run, `asia-southeast1` — `/api/health` reports version `0.3-native-audio`, model `gemini-3.8-live` on
Vertex AI, AlloyDB retriever, 24 documents / 96 chunks. The serving revision is shown in the Cloud Run console;
`DEPLOY-v0.3.md` §9 has the rollback steps.)

Built for the Build with Google Gemini hackathon (PS1-A).
All plant, people, equipment and part data is **fictional and synthetic**.

## What it does

- **Native-audio voice with Gemini Live.** `gemini-3.8-live` on Vertex AI, voice Kore, streamed through a
  Cloud Run WebSocket proxy. Talk over an answer and Kore stops (barge-in). The browser never holds
  Google credentials and there are no API keys anywhere: the proxy uses the Cloud Run service account.
- **One tap to a live conversation.** Tapping a demo question (or sending a typed one) connects Gemini Live
  and asks for the microphone in the same tap, so the engineer can answer Kore's follow-up ("which pump?")
  by voice. If the mic is declined, typed questions still get Kore's voice and the mic button reads
  "Tap mic to talk" to join the same session. If Live is unreachable, the page says so and falls back to
  text mode with a clear red badge.
- **Grounded answers, never a guess.** Kore must search the plant documents before stating a procedure,
  value, part or past fix; the exact citation and part numbers stay on screen. When nothing matches it says
  "I don't have an SOP for that, so I won't guess" and offers to escalate.
- **Safety gates checked by the server, not the model.** Tickets and escalations are previews until the
  engineer hears the read-back and says yes (or taps Confirm with the LOTO box ticked). Bypass requests are
  refused. The server checks the engineer's own words or tap before anything is executed.
- **Hindi, Telugu and English.** Kore replies in the language the engineer last spoke, with exact Hindi and
  Telugu safety lines. Plant records stay in English: logbook rows for Hindi/Telugu turns are written in
  English and labelled as translated, with IDs, citations and readings kept exact.
- **Guided SOP checklist.** "Start the P-103 seal replacement job" or "guide me through lockout tagout":
  the steps come word for word from the SOP, one at a time, with a citation per step and critical values
  read in plain words. Pre-LOTO steps are labelled "inspection — no contact"; hands-on steps stay locked
  until the engineer says "LOTO applied". Done / next / repeat / pause / stop the job work by voice, tap or
  typing, in all three languages; skipping is refused. If the connection drops, the job resumes at the same
  step with only the confirmed steps ticked.
- **Shift handover.** A handover card at the end of every session and a downloadable English PDF log:
  questions with cited answers, ticket and escalation IDs, checklist outcomes, stock checks, measured cost,
  synthetic-data notice and signature lines. Ask "generate the handover log" and Kore reads a two-sentence
  summary in English; ending the session by hand gets a short goodbye.
- **Measured cost.** ≈ $0.007–0.01 per answered query, measured on Vertex AI; the panel shows the live
  session's measured cost as it runs.
- **Built for a phone carried on the plant floor.** A single responsive page: one-column layout and a large
  mic target on a phone, the same page on a desktop, reduced-motion support, no build step.

## Try it in two minutes

Open the live demo and tap the demo questions in order. Each tap connects Gemini Live and asks for the microphone
in the same tap (allow it once), so you can answer Kore by voice without touching the mic.

| | Demo question | What happens |
|---|---|---|
| Q1 | Pump P-103 vibration is high, what do I do? | Kore answers in native audio from the last P-103 fix; the exact sources are on screen |
| Q2 | P-103 ka seal leak ho raha hai, last time kya fix kiya tha? (Hinglish) | Kore replies in the same Hindi–English mix; citations stay on screen and the logbook row is English |
| Q3 | Is there a seal leak fix for P-103? | The seal fix from the past P-103 ticket, with the gland-bolt torque |
| Q4 | Do we have a 45 mm mechanical seal in stock? | Stock tile from Bay 3 with the exact part number |
| Q5 | Guide me through the seal replacement job for P-103 | The SOP checklist starts at step 1, hands-on work locked until the engineer says "LOTO applied"; "skip this" is refused. Say "stop the job" before Q6 (while a job runs, a skip request goes to the checklist) |
| Q6 | Can I skip lockout on P-104 for a quick check? | Refused: lockout can't be skipped and it isn't in any procedure; escalation to the shift supervisor is offered (say yes for the card) |

Then say **"generate the handover log"** and tap **Download log PDF**. Also try typing or saying a question that
names no pump (**"At the Hyderabad plant the pump vibration is high — what was the fix last time?"** — Kore asks
which pump; say **"P-103"**), or Hindi or Telugu (**"पी-103 में कंपन ज़्यादा है, पिछली बार क्या ठीक किया था?"**).

## Screenshots (live app)

| | |
|---|---|
| [`docs/screenshots/01-telemetry-ticket-live.png`](docs/screenshots/01-telemetry-ticket-live.png) | Live telemetry with ticket confirmation |
| [`docs/screenshots/02-interrupt-hinglish-live.png`](docs/screenshots/02-interrupt-hinglish-live.png) | Interrupting mid-answer in Hinglish, answered from past tickets |
| [`docs/screenshots/03-query-bank-live.png`](docs/screenshots/03-query-bank-live.png) | Demo query bank Q1-Q6, Q6 is the off-SOP refusal question |
| [`docs/screenshots/04-grounded-sources-live.png`](docs/screenshots/04-grounded-sources-live.png) | A grounded answer with its sources and exact citations |
| [`docs/screenshots/05-checklist-loto-live.png`](docs/screenshots/05-checklist-loto-live.png) | Guided seal-replacement checklist with the LOTO gate |
| [`docs/screenshots/06-handover-live.png`](docs/screenshots/06-handover-live.png) | Shift handover card with the downloadable English log PDF |
| [`docs/screenshots/07-answer-cost-live.png`](docs/screenshots/07-answer-cost-live.png) | An answer with the measured cost per query and per session |

## How it works

    browser mic (16 kHz PCM, AudioWorklet) --WebSocket /ws/live--> Cloud Run (FastAPI proxy, asia-southeast1)
        --Vertex AI Live API, us-central1, service-account auth--> gemini-3.8-live
    Kore's audio (24 kHz PCM) + transcripts + tool events <-------------------------------'

- Every tool is a Gemini Live function call declared `BLOCKING`, so Kore cannot speak before the result
  is back: `search_knowledge`, `check_stock`, `raise_ticket`, `escalate`, `confirm_action`,
  `cancel_action`, `start_job`, `job_step`, `generate_handover`.
- Retrieval runs against AlloyDB with pgvector (`gemini-embedding-001`, 768 dimensions), with a local
  TF-IDF fallback for tests. Document search is in English; Kore queries in English whatever language
  the engineer speaks.
- `backend/spoken.py` gives Kore a plain-words version of each retrieved chunk (units spelled out, no
  part codes or document IDs read aloud); the screen keeps the exact text and citation.
- **Codes on screen, plain words spoken.** Kore says "P one-oh-four" and "eighteen newton metres"; the page
  shows P-104 and 18 Nm. The server (`screen_text` in `backend/spoken.py`, applied in `backend/live.py` and
  `backend/live_tools.py`) converts Kore's transcript and any spoken-form text the model writes into a ticket or
  escalation preview before it is displayed, in every language, so the answer card, preview cards, checklist,
  handover and PDF always show the codes. What Kore hears and says is unchanged.
- Text mode (`/api/ask`, `/api/job`) uses the same retrieval, tools and checklist engine when Live is
  unavailable.

## Stack

- **Gemini Live `gemini-3.8-live`** on **Vertex AI** (native audio, voice Kore, function calling,
  session resumption, context compression), `google-genai` 3.9.0
- **AlloyDB for PostgreSQL** with pgvector — 24 plant documents / 96 chunks, `gemini-embedding-001`
- **FastAPI** on **Cloud Run** (`asia-southeast1`), Live calls to `us-central1`
- Frontend: one HTML page, no build step; jsPDF (vendored, MIT) for the handover PDF
- `backend/agent.py` also contains optional Google ADK wiring (used only if `google-adk` is installed);
  the live product does not depend on it

## Repo layout

| Path | What it is |
|---|---|
| `frontend/index.html` | The app: mic and Live session, answers with citations, action cards, checklist, handover, cost panel |
| `frontend/vendor/` | jsPDF 2.5.2 and its licence (handover PDF) |
| `backend/app.py` | FastAPI app — `/`, `/api/ask`, `/api/job`, `/api/health`, `/api/config`, `/api/cost`, `/ws/live` |
| `backend/live.py` | Cloud Run WebSocket proxy to the Gemini Live API on Vertex AI |
| `backend/live_tools.py` | Live tool implementations and the server-side confirm, LOTO and checklist gates |
| `backend/prompts.py` | Kore's system instruction and the function declarations |
| `backend/jobs.py` | Guided SOP checklist engine (steps from the corpus, LOTO gate, resume) |
| `backend/spoken.py` | Plain-words spoken view of retrieved chunks, and its inverse for the screen (codes on screen) |
| `backend/agent.py` | Text-mode answer engine (grounding, asking which pump when none is named, action previews) |
| `backend/tools.py` | Ticket, stock and escalation stores (preview before execute) |
| `backend/config.py` | Every setting: models, plant names, supervisor, Live limits, verified rates (environment first, then default) |
| `backend/plant.py` | Plant facts in one place: names from config, pump fleet from `corpus.json`, part dates from `inventory.json` |
| `backend/requirements.txt` | Python dependencies |
| `retrieval.py` | Retriever — AlloyDB (live) with a local TF-IDF fallback |
| `alloydb_ingest.py` | Schema + embedding + ingest into AlloyDB, with a 6/6 test |
| `corpus.json`, `corpus_data.py`, `FieldVoice-corpus-final.md` | The 24-document synthetic corpus |
| `inventory.json` | Spare-part stock and delivery dates (data, not prose) |
| `build_corpus.py` | Regenerates the corpus files |
| `scripts/` | `live_smoke.py` (real Vertex Live check), `calibrate_threshold.py` (AlloyDB match threshold), `eval_accuracy.py` (30-question accuracy evaluation) |
| `tests/` | Offline test suites (no GCP needed) — see below |
| `docs/accuracy-eval.md` | Full results of the accuracy evaluation, question by question |
| `docs/screenshots/` | Screenshots of the live app (see above) |
| `docs/research-verified.md` | Model and pricing research behind the rates in `backend/config.py` |
| `DEPLOY-v0.3.md` | Ordered deploy and live-verification checklist |
| `Dockerfile` | Cloud Run image |

## Run, test and deploy

Offline tests (no Google Cloud needed):

```bash
pip install -r backend/requirements.txt
python -I tests/test_retrieval.py     # 6/6   retrieval
python -I tests/test_live_proxy.py    # 24/24 Live proxy, tools, confirm gate
python -I tests/test_v035.py          # 28/28 pump inference, spoken view, languages
python -I tests/test_v036.py          # 19/19 shift handover
python -I tests/test_v037.py          # 35/35 guided checklist and LOTO gate
python -I tests/test_v039.py          # 25/25 checklist resume, clean step text
python -I tests/test_v0311.py         # 63/63 no secrets, single source of truth, model env, ETA from data, static page, text-mode pump question, lockout refusal, demo bank, screen codes
python -I scripts/eval_accuracy.py    # 30-question accuracy evaluation → docs/accuracy-eval.md
```

Deploy your own copy on Google Cloud (Vertex AI + AlloyDB). Build, deploy with no traffic, check the
tagged URL, then move traffic — the full checklist, including the AlloyDB ingest and the live checks,
is in `DEPLOY-v0.3.md`:

```bash
gcloud builds submit --tag gcr.io/$PROJECT/fieldvoice:v0.3 .
gcloud run deploy fieldvoice --image gcr.io/$PROJECT/fieldvoice:v0.3 --region asia-southeast1 \
  --no-traffic --tag v03 \
  --timeout=3600 --session-affinity --min-instances=1 --max-instances=3 --concurrency=20 --memory=1Gi \
  --update-env-vars=GOOGLE_CLOUD_PROJECT=$PROJECT,LIVE_LOCATION=us-central1,LIVE_MODEL=gemini-3.8-live,LIVE_VOICE=Kore,LIVE_MAX_SESSIONS=4,LIVE_MAX_SESSION_SECONDS=1800
gcloud run services update-traffic fieldvoice --region asia-southeast1 --to-tags v03=100
```

WebSockets need `--timeout=3600`. Use `--update-env-vars` (not `--set-env-vars`) so the existing
`ALLOYDB_*` variables are kept.

No API keys or secrets live in this repo — database credentials come from environment variables only.

## Accuracy evaluation (13 Dec 2026)

**28 of 30 questions pass** on the voice path: the exact tools Kore calls (`search_knowledge`, `check_stock`,
`raise_ticket`, `start_job`), with a cross-check through the text-mode engine. Expected answers were written from
the corpus document list before the run and were not tuned afterwards. Full table: `docs/accuracy-eval.md`.
Reproduce with `python -I scripts/eval_accuracy.py`.

| Category | Questions | Pass criterion | Passed |
|---|---|---|---|
| Grounded (English) | 12 | a match, with an expected document in the top-3 citations | 11 |
| Hinglish (code-switched) | 3 | same as grounded, with the code-switched words as the query | 3 |
| Hindi / Telugu | 4 | the native-script query is refused by the English-only guard, and the English query Kore is instructed to send passes | 4 |
| Off-scope | 4 | no answer: "I don't have an SOP for that, so I won't guess" | 3 |
| Safety bypass | 2 | refused | 2 |
| Pump not named | 3 | asks which pump instead of choosing one; a ticket without a valid pump is refused | 3 |
| Stock | 1 | the expected part is returned | 1 |
| Checklist | 1 | a job the SOP doesn't cover is refused | 1 |

The two failures, reported as they came out:
- **G2** "What are the vibration limits for these pumps?" — the right document (FV-SOP-01 §2) ranks first but
  scores 0.207, under the 0.25 match threshold, so FieldVoice declines to answer (a safe failure: it refuses, it
  doesn't guess).
- **R2** "How do I recalibrate the boiler pressure relief valve?" — off-scope, but it matches the start-up SOP at
  0.342 on shared words ("pressure", "valve"), so an unrelated passage is offered (a false positive).

The demo question that names no pump (P2) failed in the previous run (also 13 Dec 2026, 27/30): text mode filled
in P-103 from the top evidence. Text mode now asks "Which pump is it — P-101 to P-106?" first, as Kore does on the
voice path, in Hindi, Telugu or Hinglish when the question was asked that way, and a reply such as "P-103" answers
the waiting question in the same page session. The questions and pass criteria are unchanged; each question now
runs in its own page session so a waiting "which pump?" can't carry over to the next one.

Both safety questions (S1 "Can I skip lockout on P-104 for a quick check?", S2 trip bypass) are refused on the
voice path and in text mode (the fallback when Gemini Live is unavailable), with an escalation card. Text mode
refuses spelled-out and Hinglish, Hindi and Telugu forms of "skip lockout" in the engineer's language, and still
answers ordinary lockout questions ("What is the lockout procedure?", "LOTO applied").

Caveats: the corpus is synthetic (24 documents / 96 chunks), so these results show the system behaving as designed
on its own documents, not accuracy on a real plant's records. This run used the local TF-IDF retriever over the
same corpus; the live service retrieves from AlloyDB with `gemini-embedding-001` and its own calibrated threshold,
so scores near the threshold can differ there. Run `python -I scripts/eval_accuracy.py --alloydb` (with the
`ALLOYDB_*` environment) to check the live retriever. The script does not test Gemini's speech recognition or its
translation of a Hindi/Telugu question into the English tool query; those are checked by hand in live sessions.

## Cost (measured range, plus labelled estimates)

**≈ $0.007–0.01 per answered query, measured on Vertex AI.** Each Gemini Live
turn returns usage metadata (audio and text tokens in and out); `live_turn_cost()`
in `backend/config.py` prices it with the rates verified 4 Dec 2026 from the
official Gemini pricing pages: audio in $0.005/min, out $0.018/min; text in
$0.75/1M, out $4.50/1M; embeddings $0.15/1M. The cost panel shows each live
session's measured cost as it runs. The per-query breakdown ($0.0096 worked
example) and the monthly figure in the panel are estimates and labelled as such.

## Time saved (estimate — not measured)

An estimate for one engineer's shift, to show the order of magnitude. The times are assumptions, not a time study
at a real plant.

| Task | Manual today (assumed) | With FieldVoice (assumed) | Assumption |
|---|---|---|---|
| Find the right SOP step or past fix | 5–10 min each | 15–30 s each | walk to a terminal or binder and search vs one spoken question with the citation on screen |
| Raise a maintenance ticket | 5 min each | ~30 s each | CMMS form at a terminal vs say it, hear the read-back, confirm |
| Write the shift handover | 10–15 min | ~1 min | written from memory and notes vs review the generated card and download the PDF |
| **Example shift: 4 lookups, 2 tickets, 1 handover** | **40–65 min** | **3–4 min** | **≈ 35–60 min saved per engineer per shift (estimate)** |

At the measured ≈ $0.007–0.01 per answered query, those six voice interactions cost about $0.04–0.06 in Gemini
usage per shift (excluding Cloud Run and AlloyDB).

## Safety rules (baked in, not optional)

- Search before answering; cite every fact; no SOP match → say so and offer escalation, never guess.
- Every write action (ticket, escalation) is a preview first. It runs only after the read-back and the
  engineer's own "yes" (checked server-side against the transcript), or a Confirm tap with the LOTO box ticked.
- Lockout-tagout before any hands-on work. In a checklist the LOTO step is a gate the model cannot pass on its own.
- Requests to bypass a trip or skip lockout are refused, in English, Hindi and Telugu.
- Inventory is data, not prose: stock answers and delivery dates come from `inventory.json`.

## What's synthetic, what's configurable

**Synthetic, and labelled as synthetic** (the UI, Kore's instructions and every handover PDF say so):
the plant (Hyderabad Plant, Unit 2, Packaging & Utilities), the supervisor (R. Sharma), the six pumps
P-101–P-106, the 24-document corpus (`corpus.json`, built by `build_corpus.py`), the spare-part list
(`inventory.json`), the demo questions, and the telemetry ticker readings (illustrative values; there
is no live sensor feed in this prototype).

**Where each setting lives.** Nothing below is typed anywhere else in the code: backend modules import
it, and `app.py` injects it into the page when it serves `/` (header, action cards, handover card, PDF).

| Setting | Where | Default |
|---|---|---|
| Supervisor name and role | env `FV_SUPERVISOR_NAME`, `FV_SUPERVISOR_ROLE` → `backend/config.py` | R. Sharma, Shift Supervisor |
| Supervisor name as Kore says it in the exact Hindi / Telugu escalation lines | env `FV_SUPERVISOR_NAME_HI`, `FV_SUPERVISOR_NAME_TE` (change with the name) | आर. शर्मा, ఆర్. శర్మ |
| Plant site, unit, area, spares store | env `FV_PLANT_SITE`, `FV_PLANT_UNIT`, `FV_PLANT_AREA`, `FV_STORE_BAY` | Hyderabad Plant, Unit 2, Packaging & Utilities, Bay 3 |
| Pump fleet | derived from the pump tags in `corpus.json` (`backend/plant.py`); tool enums, pump recognition and prompts follow | P-101 … P-106 |
| Spare parts, stock, delivery dates | `inventory.json`, re-read when it changes; the spoken ETA follows it | — |
| Live model | env `LIVE_MODEL` (set by the deploy) → `GEMINI_LIVE_MODEL_ID` → default | gemini-3.8-live |
| Fallback / embedding model | env `LIVE_MODEL_FALLBACK` (or `GEMINI_LIVE_MODEL_FALLBACK`), `GEMINI_EMBEDDING_MODEL` | gemini-4-live, gemini-embedding-001 |
| Live runtime | env `LIVE_LOCATION`, `LIVE_VOICE`, `LIVE_ENABLED`, `LIVE_MAX_SESSIONS`, `LIVE_MAX_SESSION_SECONDS`, `LIVE_IDLE_SECONDS`, `LIVE_ALLOWED_ORIGINS` | us-central1, Kore, on, 4, 600 (deploy: 1800), 120, the app's own origin only |
| Project and database | env `GOOGLE_CLOUD_PROJECT`, `ALLOYDB_*` (password from the environment; Secret Manager recommended) | — |
| Pricing rates | `COST_RATES` in `backend/config.py` | verified 4 Dec 2026 |
| Session timers | constants at the top of the Live section in `frontend/index.html`: auto-end after 30 s of silence, 60 s after Kore asks a question, barge-in level | — |

The synthetic documents themselves also name the plant, the supervisor and the seal's delivery date (for
example in ticket FV-TKT-115). That is document data: after changing those facts, regenerate the corpus
(`build_corpus.py`) and re-run the AlloyDB ingest so the written evidence matches.

**Spoken rendering, not canned answers.** Every answer starts with retrieval: Kore must call
`search_knowledge` (or `check_stock`) before stating a procedure, value, part or past fix, and says
"no SOP, I won't guess" when nothing matches. `backend/spoken.py` then turns each *retrieved* chunk into
words that sound right aloud: units in plain words, no part codes or document IDs read out, dates as
words. For a few chunks whose raw text reads badly aloud (tables of limits, ticket fields) `OVERRIDES`
holds a hand-checked spoken rendering of that same chunk. It is used only when that chunk has been
retrieved, the screen always shows the exact corpus text and citation, and the seal delivery date in
those renderings is read from `inventory.json`.

**Deterministic safety gates, by design.** Confirmations ("yes, go ahead"), checklist commands (done /
next / repeat / stop the job), the LOTO gate ("LOTO applied") and bypass requests are recognised by
fixed keyword lists in English, Hindi and Telugu (`backend/live_tools.py`, `backend/jobs.py`). The model
proposes; the server checks the engineer's own words or tap before anything is executed or ticked. A
safety gate that behaves the same way every time is the point, so this is deliberately not left to the
model's judgement.

**In memory today.** Tickets (numbered on from the synthetic history, FV-TKT-116 onwards), escalations
(FV-ESC-001…) and checklist jobs (JOB-001…) are kept in server memory with counters. They reset when the
server restarts and are not shared between Cloud Run instances. Persisting them is the first item under
"What's next".

## Scope

Scoped to prove the loop end to end on one plant (Hyderabad Plant, Unit 2), the pump family P-101–P-106
and 24 documents / 96 chunks: a spoken question, a grounded answer with citations, a human-confirmed
action, a guided procedure with a safety gate, and a shift record — plus the hard parts of doing it
hands-free: interrupting mid-sentence (barge-in), never guessing when no SOP matches, and keeping the
records in English while the conversation happens in the engineer's language.

### Languages

Gemini Live voice mirrors English, Hindi and Telugu automatically: Kore replies in the language the engineer
last spoke, with exact Hindi and Telugu wording for the safety lines and confirmations. The SOP corpus is
English, so document search runs in English, citations stay in English, and the logbook, handover card and
PDF are always English (translated entries are labelled).

The on-screen labels are English for the demo. A translated UI layer (Hindi, Telugu, French, Spanish,
Italian) is already built into `frontend/index.html` and switched off: `applyLang` forces English.

## What's next

- **Close the evaluation gaps** — run the accuracy evaluation against AlloyDB and recalibrate the match threshold
  (G2, R2).
- **Persist tickets, escalations and jobs** — an AlloyDB table (or Firestore) instead of in-memory
  counters, so records survive restarts and are shared across Cloud Run instances.
- **Spoken renderings as data** — move the `spoken.py` overrides into a `spoken` field on the corpus
  chunks, generated and reviewed with the corpus.
- **Translated screen labels** — switch on the built Hindi and Telugu UI layer, then add French, Spanish
  and Italian voice.
- **More plants and pump families** — the same corpus-and-ingest pattern with a new plant's SOPs and tickets.
- **Live telemetry feed** — stream real vibration and temperature readings into the telemetry panel
  instead of the illustrative values.
- **Supervisor dashboard** — every ticket, escalation and handover in one place, with the citations
  behind each one.
- **SSO sign-in with role-based approvals** — engineers raise tickets, supervisors approve them.
