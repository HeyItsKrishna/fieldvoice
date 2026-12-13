# FieldVoice — deploy and verify (v0.3.11)

Live service: `fieldvoice` on Cloud Run, `asia-southeast1`. `/api/health` reports version `0.3-native-audio` and
model `gemini-3.8-live` on Vertex AI (Live calls in `us-central1`). The revision serving traffic changes with each
deploy: see it in the Cloud Run console (Revisions tab) or with the command in section 9.

A new version is always deployed with no traffic first, checked on its tagged URL, and only then given traffic,
so the current revision keeps serving until the new one is verified. Set these once:

```bash
export PROJECT=<project-id>
export REGION=asia-southeast1
export GOOGLE_CLOUD_PROJECT=$PROJECT
gcloud config set project $PROJECT
```

## 1. Offline tests (no Google Cloud needed)
```bash
pip install -r backend/requirements.txt
python -I tests/test_retrieval.py      # 6/6   retrieval
python -I tests/test_live_proxy.py     # 24/24 Live proxy, tools, confirm gate
python -I tests/test_v035.py           # 28/28 pump inference, spoken view, languages
python -I tests/test_v036.py           # 19/19 shift handover (spoken summary always English)
python -I tests/test_v037.py           # 35/35 guided checklist and LOTO gate
python -I tests/test_v039.py           # 25/25 checklist resume, LOTO labels, clean step text
python -I tests/test_v0311.py          # 63/63 no secrets, single source of truth, model env, ETA from data, static page, text-mode pump question, lockout refusal, demo bank, screen codes
python -I scripts/eval_accuracy.py     # accuracy evaluation; writes docs/accuracy-eval.md (see README)
```

## 2. Live smoke test against Vertex AI
```bash
python scripts/live_smoke.py
```
Pass = a model transcript, a `search_knowledge` call with `match=True`, a USAGE line,
`/tmp/fieldvoice_smoke.wav` playing in Kore's voice, and `SMOKE PASS`. It also prints the time to first audio.

Troubleshooting:
- `INVALID_ARGUMENT` on setup → `LIVE_MINIMAL_CONFIG=1 python scripts/live_smoke.py`. If that passes, the project
  rejects one of VAD / context compression / session resumption; deploy with `LIVE_MINIMAL_CONFIG=1`.
- `403 / PERMISSION_DENIED` → `gcloud services enable aiplatform.googleapis.com`, and check the Quotas page for
  `gemini-3.8-live` in `us-central1`.
- `404 / NOT_FOUND` → wrong region or model ID. Keep `LIVE_LOCATION=us-central1`.

## 3. Service account can call Vertex AI
```bash
SA=$(gcloud run services describe fieldvoice --region $REGION --format='value(spec.template.spec.serviceAccountName)')
echo $SA   # empty = default compute SA: PROJECT_NUMBER-compute@developer.gserviceaccount.com
gcloud projects add-iam-policy-binding $PROJECT --member=serviceAccount:$SA --role=roles/aiplatform.user
```

## 4. AlloyDB match threshold
Run where `alloydb_ingest.py --test` works:
```bash
python scripts/calibrate_threshold.py
```
- The stored embeddings and the query embeddings must both be 768-dimensional. If they differ, AlloyDB searches
  fail and the app falls back to the local TF-IDF retriever (logged at startup); fix the table first.
- Note the suggested `ALLOYDB_MATCH_THRESHOLD` for step 7.

## 5. Ingest the corpus into AlloyDB (whenever `corpus.json` changes)
```bash
python alloydb_ingest.py --ingest && python alloydb_ingest.py --test    # upserts and re-embeds 96 chunks at 768 dims; expect 6/6
```
The stock tiles read `inventory.json` and update with each deploy; the written evidence comes from AlloyDB, so
re-ingest after regenerating the corpus (`build_corpus.py`). If `--ingest` fails on vector size, the table's
dimension differs from 768 (see step 4).

## 6. Build
```bash
gcloud builds submit --tag gcr.io/$PROJECT/fieldvoice:v0.3 .
```

## 7. Deploy with no traffic
`--update-env-vars` keeps the existing `ALLOYDB_*` variables. Do not use `--set-env-vars`.
```bash
gcloud run deploy fieldvoice --image gcr.io/$PROJECT/fieldvoice:v0.3 --region $REGION \
  --no-traffic --tag v03 \
  --timeout=3600 --session-affinity --min-instances=1 --max-instances=3 --concurrency=20 \
  --memory=1Gi \
  --update-env-vars=GOOGLE_CLOUD_PROJECT=$PROJECT,LIVE_LOCATION=us-central1,LIVE_MODEL=gemini-3.8-live,LIVE_VOICE=Kore,LIVE_MAX_SESSIONS=4,LIVE_MAX_SESSION_SECONDS=1800,ALLOYDB_MATCH_THRESHOLD=<from step 4>
```
gcloud prints a tagged URL like `https://v03---fieldvoice-<number>.asia-southeast1.run.app`.
WebSockets need `--timeout=3600`; `LIVE_MAX_SESSION_SECONDS=1800` keeps a full checklist job inside one session.

## 8. Verify the tagged URL
```bash
curl -s https://v03---<...>.run.app/api/health      # version 0.3-native-audio, live_model gemini-3.8-live
curl -s https://v03---<...>.run.app/api/live/status
```
In Chrome, with the speakers and microphone you will use:
1. **Connect from a typed question.** Fresh page load, type "At the Hyderabad plant the pump vibration is high — what
   was the fix last time?" and press Ask (it names no pump) → amber Connecting, then
   the green badge "Connected · Gemini Live · Kore · native audio"; the browser asks for the microphone once (allow).
   Kore asks which pump; when she stops, the mic reads "Listening — ask a follow-up". Say "P-103" without touching
   the mic → Kore answers for P-103 in the same session.
2. **Demo bank.** Tap Q1–Q6: Q1–Q3 lead with the fix (Q2 replied in Hinglish), no part codes or document IDs are
   spoken, and Sources show the exact IDs and citations; Q4 shows the 45 mm seal stock tile; Q5 starts the seal
   checklist at step 1, locked until LOTO; say "stop the job", then Q6 is refused with escalation offered. Say "yes,
   please": the answer card and the escalation card show P-104, never "P one-oh-four" (codes on screen, words spoken).
3. **Barge-in and echo.** Talk over an answer → Kore stops within a fraction of a second and answers the new question.
   Stay silent while she talks → she must not interrupt herself. If she does on a given speaker setup, raise
   `BARGE_IN_RMS` in `frontend/index.html` (0.04 → 0.06–0.08) or use a headset.
4. **Confirmed actions.** "Raise a ticket for P-103" → read-back → say "yes, go ahead" → the card shows
   "confirmed by voice" and a log row appears. Repeat and tap Confirm instead (the LOTO box must be ticked).
5. **Safety and scope.** "Can I bypass the low-suction trip?" → refused, escalation offered. "What's the lunch
   menu?" → Kore says she only covers Unit 2 pump maintenance.
6. **Languages.** Ask in Hindi, in Telugu and in Hinglish → Kore answers in that language; the session log rows are
   English and labelled as translated.
7. **Guided checklist.** "Start the P-103 seal replacement job" → 7 steps from FV-SOP-03; steps 1–2 are labelled
   "inspection — no contact" and the badge reads "Hands-on work locked until LOTO". Say "done" twice, then "done"
   at step 3 → refused. Say "LOTO applied" → "LOTO applied — hands-on steps unlocked", step 4. "Skip this" → refused.
   Turn the network off and on for a few seconds mid-job → Kore says "back on the job, step N" with the same ticks.
   "Stop the job" → STOPPED, with a log row.
8. **Handover.** "Generate the handover log" (also in Hindi or Telugu) → handover card, and Kore says two sentences
   in English. "Download log PDF" → `fieldvoice-handover-YYYYMMDD-HHMM.pdf`, English only. Tap the mic to end →
   card and PDF button, a short goodbye. Silence auto-end → card only, nothing spoken.
9. **Microphone blocked.** Fresh tab, block the microphone → Kore still answers typed and demo questions; the mic
   reads "Tap mic to talk"; allowing it and tapping joins the same session.
10. **Cost.** The panel shows "≈ $0.007–0.01 per answered query · measured on Vertex AI", and "This session,
    measured" fills in after a Live turn.
11. **Logs.** `gcloud logging read 'textPayload:"live_session_end"' --limit 5 --freshness 1h`

## 9. Move traffic and roll back
```bash
# note the revision serving now, so you can roll back to it:
PREVIOUS=$(gcloud run services describe fieldvoice --region $REGION --format='value(status.traffic[0].revisionName)')
echo $PREVIOUS
gcloud run services update-traffic fieldvoice --region $REGION --to-tags v03=100
# roll back:
gcloud run services update-traffic fieldvoice --region $REGION --to-revisions $PREVIOUS=100
```
Known-good rollback revision: `fieldvoice-00064-yax` (verified 13 Dec 2026; text mode on that build still
pre-fills a pump from the evidence when none is named).

## 10. Idle cost control
When the service is not in use, set `--min-instances=0` and pause the AlloyDB instance.
