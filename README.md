# FieldVoice — Prototype v0.2 (live on Cloud Run)

Voice-first agent for field engineers at Hyderabad Plant, Unit 2.
Ask by voice in English → grounded answer with SOP citation → raise a ticket,
check spare-part stock, escalate to the supervisor — with human confirm first.

**Live demo:** https://fieldvoice-129030388134.asia-southeast1.run.app
(rev `fieldvoice-00032-fsq`, verified live 6 Dec 2026 — health `0.2-live`,
AlloyDB retriever, `gemini-3.8-live` verified, 24 docs / 96 chunks)

Built for the Build with Google Gemini hackathon (PS1-A).
All plant, people, equipment and part data is **fictional and synthetic**.

## How it works

1. The engineer asks by voice (or text fallback) — e.g. "Pump P-103 vibration
   is high, what fixed it last time?"
2. FieldVoice answers only from SOPs, manuals and past tickets, with citations.
   If no SOP matches, it says so and escalates — it never guesses.
3. Only after a human confirms: raise a ticket, check spare-part stock,
   escalate to the supervisor. Safety-critical actions need an explicit
   confirm, and LOTO is required before hands-on work.

The demo also shows mid-sentence interruption (barge-in): interrupt the
spoken answer and the mic takes over immediately.

## Stack

- **Gemini Live `gemini-3.8-live`** (GA, Recommended) + Google ADK + MCP tools
- **AlloyDB RAG** — 24 plant documents / 96 chunks, `gemini-embedding-001`
  (768-dim), pgvector
- **FastAPI** on Cloud Run (`asia-southeast1`)
- Frontend is a single page with no build step: tap-to-talk mic, text
  fallback, citations, confirm cards, cost panel

## Repo layout

| Path | What it is |
|---|---|
| `frontend/index.html` | The live UI (mic, answers, action cards, cost panel) |
| `backend/app.py` | FastAPI app — `/`, `/api/ask`, `/api/health`, `/api/cost` |
| `backend/agent.py` | ADK agent skeleton + confirm-gated tools |
| `backend/tools.py` | Ticket / stock / escalation tools (preview before execute) |
| `backend/config.py` | Model IDs, verified rates, per-query cost estimate |
| `backend/requirements.txt` | Python dependencies |
| `retrieval.py` | Retriever — AlloyDB (live) with a local TF-IDF fallback |
| `alloydb_ingest.py` | Schema + embedding + ingest into AlloyDB, with a 6/6 test |
| `corpus.json`, `corpus_data.py`, `FieldVoice-corpus-final.md` | The 24-doc synthetic corpus |
| `inventory.json` | Spare-part stock (data, not prose) |
| `build_corpus.py` | Regenerates the corpus files |
| `tests/test_retrieval.py` | Retrieval tests — must be 6/6 |
| `Dockerfile` | Cloud Run image |
| `docs/screenshots/` | Screenshots of the final live app (hero, mic, query bank, off-SOP, cost, session log) |

## Run it

The live demo link above is the fastest way to try it. To deploy your own
copy on Google Cloud (Vertex AI + AlloyDB):

```bash
export ALLOYDB_PASSWORD='<your AlloyDB postgres password>'
gcloud builds submit --tag gcr.io/<PROJECT_ID>/fieldvoice:v0.2 .
gcloud run deploy fieldvoice --image gcr.io/<PROJECT_ID>/fieldvoice:v0.2 \
  --region asia-southeast1 --platform managed --allow-unauthenticated
```

No API keys or secrets live in this repo — database credentials come from
environment variables only.

## Cost (estimate — not measured)

About **$0.0096 per demo query** (estimate: text-in token count not yet
measured from a Live run). Rates verified 4 Dec 2026 from the official
Gemini pricing pages: audio in $0.005/min, out $0.018/min; text in
$0.75/1M, out $4.50/1M; embeddings $0.15/1M. See `backend/config.py` for
the worked example.

## Safety rules (baked in, not optional)

- Confirm-back for voice queries; preview-before-execute for every write action.
- Safety-critical actions (raise ticket, escalate) require explicit human confirm.
- No SOP match → say so + escalate, never hallucinate. LOTO mandatory.
- Inventory is data, not prose: stock answers come from `inventory.json`.

## Scope

Scoped to prove the loop end to end: 1 plant (Hyderabad Plant, Unit 2),
pump family P-101–P-106, 24 documents / 96 chunks, English-first voice.
What the demo proves is the loop itself — a voice question, a grounded
answer with citations, and a human-confirmed action — plus the two hard
parts of doing it hands-free: mid-sentence interruption (barge-in) and
never guessing when no SOP matches.

### Languages — built, switched off for the demo

The multilingual layer is fully configured in the frontend
(`frontend/index.html`): UI strings, demo-bank questions, greetings and
spoken summaries are translated for Hindi, Telugu, French, Spanish and
Italian, and the mic recognition language and the spoken-answer voice
follow the selected language. SOP citations stay in English, because
that is what the corpus is written in.

For this demo it is forced to English — one line in `applyLang` plus a
hidden selector — so the judging demo stays in a single language.
Switching it on is a one-line change, and Hindi and Telugu voice are
first in line: they are the languages the Hyderabad plant floor
actually speaks.

## What's next

- **Multilingual voice** — enable the Hindi and Telugu layer already in
  the code, then French, Spanish and Italian.
- **More plants / pump families** — the same corpus-and-ingest pattern,
  a new plant's SOPs and tickets.
- **Live telemetry feed** — stream real vibration / temperature readings
  into the demo telemetry panel instead of the canned P-103 values.
- **Supervisor dashboard** — every raised ticket and escalation in one
  place, with the citations behind each one.
- **SSO sign-in with role-based approvals** — engineers raise tickets,
  supervisors approve them.
