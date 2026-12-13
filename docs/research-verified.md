# FieldVoice — Verified models & pricing (v0.2 prep, 4 Dec 2026)

> Research record from 4 Dec 2026, made before v0.3. The model (`gemini-3.8-live`) and the rates verified
> here are the ones the current app uses (`backend/config.py`).

Checked 4 Dec 2026, offline research only. No GCP calls, nothing redeemed,
nothing deployed. All rates USD, paid tier, unless stated otherwise.
**Re-check live in the console / AI Studio on Sat 5 Dec before the demo
is recorded — Google retires models fast (see conflicts below).**

## 1. Gemini Live — recommended model: `gemini-3.8-live`

**Use this one. It is the only Live model verified GA + "Recommended" on
both platforms, with no retirement date in Dec 2026.**

| Model ID | Platform | Status | Source (checked 4 Dec 2026) |
|---|---|---|---|
| `gemini-3.8-live` | Gemini Developer API (ai.google.dev) | GA, listed on pricing page | https://ai.google.dev/gemini-api/docs/pricing — "Gemini 3.8 Live, Gemini 3.8 Live Extended Thinking, and Gemini 3.1 Flash Live Preview" |
| `gemini-3.8-live` | Gemini Enterprise Agent Platform / Vertex AI | GA, **Recommended**. Low-latency voice agents. Multilingual switching, native audio, transcriptions, VAD, affective dialog, proactive audio, tool use, Live avatar | https://cloud.google.com/vertex-ai/generative-ai/docs/live-api — Supported models table |
| `gemini-3.8-live` | Google blog, 15 Sep 2026 | Launched 15 Sep 2026, $0.005/min in, $0.018/min out | https://blog.google/innovation-and-ai/technology/developers-tools/build-real-time-voice-applications-gemini-audio/ |

Why this one, not 2.5:
- Async function calling (tool calls run while audio keeps streaming),
  auto-cancel on barge-in — the interruption demo needs this.
- "Improved barge-in … even in loud and noisy environments" is stated on
  the 2.5 Live model page and carried into 3.8 Live; 3.8 adds proactive
  audio filtering, which helps in 85 dB plant noise.
- 97 languages claimed at launch (blog / third-party write-ups); the
  Vertex overview lists 24 supported languages for Live API generally —
  **conflict on language count, do not quote a number in the demo.**
  Say "Hinglish / English, code-switching" — that is what we demo.

### Other Live candidates — with warnings

| Model ID | Status | Verdict |
|---|---|---|
| `gemini-4-live` | **Verified on Developer API pricing page** (ai.google.dev/gemini-api/docs/pricing, § "Gemini 4 Live"): same rates as 3.8 Live ($0.75/$4.50 text, $3.00/$0.005/min audio in, $12.00/$0.018/min audio out). Released 2 Dec 2026. 2,000+ preset voices, Proactive Video. | **Fallback only.** NOT listed on the Vertex Live API overview page crawled 4 Dec 2026 (only 3.8-live, 2.5-live, 3.5-transcribe). Newer, less ADK example coverage. Test it only if 3.8-live fails on Sat; do not switch on demo day without a full re-test. |
| `gemini-3.8-live-extended-thinking` | GA, same rates as 3.8-live on the pricing page. Reasoning runs while talking. | Do NOT use for the demo — thinking tokens are billed as output and add latency/cost for no benefit on a 90-second scripted demo. |
| `gemini-live-2.5-flash-native-audio` | Vertex / Agent Platform: GA, "Recommended", **retirement date 13 Dec 2026, replacement `gemini-3.8-live`**. Page last updated 2026-12-04 UTC. Source: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/2-5-flash-live-api | **DO NOT USE.** Retires 7 days after the 6 Dec deadline — judges re-testing after 13 Dec would hit a retired model. This is the model the v0.1 TODO was warning about. |
| `gemini-2.5-flash-native-audio-preview-12-2025` | Gemini Developer API pricing page still lists it: text $0.50/$2.00 per 1M, audio $3.00/$12.00 per 1M. | **DO NOT USE.** Preview, and third-party trackers report the 2.5 Flash Native Audio preview family shutting down on the Developer API in Nov 2026 / 31 Mar 2027 (sources conflict on the exact date — see below). The 09-2025 preview ID in the old v0.1 comment is superseded by the 12-2025 ID and must not be used. |
| `gemini-2.5-flash-native-audio-preview-09-2025` | Superseded preview ID. | **DO NOT USE. Removed from config.py in v0.2.** |
| `gemini-3.1-flash-live-preview` | Grouped with 3.8 Live on the pricing page, same rates. Third-party trackers report shutdown 17 Nov 2026. | **DO NOT USE — conflict.** Pricing page still groups it, trackers say shut down. Treat as retired. |
| `gemini-2.0-flash-live-preview-04-09`, `gemini-3.5-transcribe-live` | 2.0: legacy preview. 3.5-transcribe: speech-to-text only, returns text not audio. | Not for this agent. Transcribe is not a conversational model. |

### Conflicts / things to re-check on Sat
1. **2.5 Native Audio shutdown date differs by platform:** Vertex says
   `gemini-live-2.5-flash-native-audio` retires 13 Dec 2026; Gemini API
   deprecation trackers give 31 Mar 2027 for
   `gemini-2.5-flash-native-audio-preview-12-2025` and 17 Nov 2026 for
   the older preview. Resolution: irrelevant once we use 3.8-live —
   do not build on any 2.5 Live ID.
2. **Language count:** 24 (Vertex overview) vs 97 (3.8 Live launch
   coverage). Do not quote either in the demo.
3. **Gemini 4 Live availability on Vertex:** listed on Developer API
   pricing, not on the Vertex Live overview. If the project is
   Vertex-based, 3.8-live is the verified path; if API-key based,
   either works, 3.8-live is the safer demo choice.
4. **Text model `gemini-2.5-flash` (non-Live):** deprecated, auto-routes
   to `gemini-3.5-flash-lite` from 1 Dec 2026 (checked 28 Nov). Not
   used by FieldVoice — do not name it in the demo.

## 2. Pricing — verified from the official Gemini Developer API pricing page

Source: https://ai.google.dev/gemini-api/docs/pricing — crawled 4 Dec 2026.
All paid tier, per 1M tokens, USD.

### `gemini-3.8-live` (and `gemini-4-live` — identical rates)

| Meter | Per 1M tokens | Per minute (Google's published equivalent) |
|---|---|---|
| Audio input | $3.00 | **$0.005/min** |
| Audio output | $12.00 | **$0.018/min** |
| Text input | $0.75 | — |
| Text output (incl. thinking) | $4.50 | — |
| Image/video input | $1.00 | $0.002/min |

Free tier: free of charge for input and output (rate-limited; do not rely
on it for the recorded demo — use the paid tier on the $100 credit).
Audio billing basis: 25 tokens/second of audio (stated on the pricing page
for Live Translate; same 25 tok/s is used across Live pricing write-ups).

### `gemini-2.5-flash-native-audio-preview-12-2025` (for comparison only)

| Meter | Per 1M tokens |
|---|---|
| Text input / output | $0.50 / $2.00 |
| Audio input / output | $3.00 / $12.00 |

No per-minute rates published in that table. Do not use — see §1.

### Embeddings

| Model | Standard | Batch | Notes |
|---|---|---|---|
| `gemini-embedding-001` | **$0.15 / 1M input tokens** | $0.075 / 1M | Text only. 2,048-token input limit. Default 3,072 dims; 768 dims usable (our `alloydb_ingest.py` uses 768). Free tier available. Source: ai.google.dev pricing, § "Gemini Embedding". Earliest shutdown listed by third parties: 14 May 2028, successor `gemini-embedding-2`. |
| `gemini-embedding-2` | $0.20 / 1M text tokens | $0.10 | Multimodal. Not needed — our corpus is text only. |

### Infra — ballpark only (official Google Cloud pricing pages, via search 4 Dec 2026)

| Service | Rate | Notes |
|---|---|---|
| AlloyDB for PostgreSQL (full, N2/C4A) | **$0.06608 / vCPU-hour** + $0.0112 / GiB-hour | Source: https://cloud.google.com/alloydb/pricing. A 2 vCPU / 8 GiB instance = 2×0.06608 + 8×0.0112 = **$0.222/hr ≈ $162/month if left on 24/7**. Do NOT leave a full AlloyDB cluster running on a $100 credit. |
| AlloyDB Express (preview) | **$0.115 / Compute Unit-hour**, storage $0.30 / GB-month, **50 free CU-hours/month for first 12 months**, pauses after 15 min idle ($0/hr paused) | Source: https://cloud.google.com/blog/products/databases/introducing-alloydb-express-for-rapid-testing-and-prototyping. **This is the right choice for the prototype.** 1 CU = 1 vCPU. |
| AlloyDB free trial | 30-day trial, 8 vCPU basic primary + up to 1 TB storage | Source: https://cloud.google.com/free — check eligibility; do not assume it stacks with the hackathon coupon. |
| Cloud Run (instance-based) | **$0.000018 / vCPU-second**, $0.000002 / GiB-second; free tier 240,000 vCPU-seconds/month | Source: https://cloud.google.com/run/pricing. Demo traffic is negligible and inside the free tier. Requests-based billing is $0.000024 / vCPU-second active — use instance-based for the demo service. |

## 3. Per-query unit economics — worked example (recommended model)

**Model: `gemini-3.8-live`. Rates from §2. Formula (now in `backend/config.py`):**

```
cost = audio_in_min × $0.005 + audio_out_min × $0.018
     + text_in_tokens / 1e6 × $0.75
     + text_out_tokens / 1e6 × $4.50
```

**Demo query — stated assumptions (label these on screen, do not present
them as measured until the Live run logs real tokens):**

| Component | Assumption | Calculation | Cost |
|---|---|---|---|
| Audio in (user speaks, Hinglish) | 12 s = 0.20 min | 0.20 × $0.005 | $0.0010 |
| Audio out (agent speaks answer) | 18 s = 0.30 min | 0.30 × $0.018 | $0.0054 |
| Text in (system prompt + retrieved SOP chunks + tool calls) | 2,500 tokens | 2,500 / 1e6 × $0.75 | $0.001875 |
| Text out (grounded answer, ~300 tokens) | 300 tokens | 300 / 1e6 × $4.50 | $0.00135 |
| **Total per query** | **30 s audio, ~2,800 tokens** | | **$0.009625 ≈ $0.0096 (~1¢)** |

Cross-check (token basis): audio at 25 tok/s → in 300 tok × $3/1M =
$0.0009 (vs $0.0010 per-minute rounded), out 450 tok × $12/1M = $0.0054
exact. Per-minute and per-token agree within rounding — use per-minute
on screen, it is what Google publishes.

**What that means:**
- 100 queries/day ≈ $0.96/day, ≈ $28.88/month.
- 1,000 queries ≈ $9.63.
- **$100 credit ≈ 10,389 queries** at this rate (Live + text only,
  excluding infra). Embeddings and Cloud Run are rounding errors at
  this scale (see below).
- Audio output dominates (56% of the query cost). Short, cited answers
  — not long spoken paragraphs — are the cheapest lever. The demo
  answer is ~70 words for exactly this reason.
- If the answer is interrupted at 0:45 (the demo beat), output audio
  stops early and the query costs less — say so in the demo recap.

**One-off costs (not per query):**
- Embeddings for the whole corpus: 96 chunks, 2,050 words, ~2,665
  tokens (words × 1.3, approx — counted from `corpus.json` 4 Dec 2026).
  2,665 / 1e6 × $0.15 = **$0.0004**. Negligible; re-embedding the
  corpus costs less than a tenth of a cent.
- AlloyDB Express for the demo weekend: a few CU-hours, inside the
  50 free CU-hours/month. Full AlloyDB left on would be ~$0.22/hr —
  **stop / pause the cluster after recording**.
- Cloud Run for the demo: inside the 240,000 free vCPU-seconds/month.

**Caveats to state in the demo / submission:**
- Text-in token count (2,500) is an estimate until the Live run logs
  real usage — system prompt + 3 retrieved chunks + tool schemas.
  Replace with measured tokens after the first Live test and re-run
  this table.
- Live sessions re-bill context as the conversation grows; a long
  multi-turn session costs more than the single-query figure above.
  The demo is one query + one interruption + actions, so the figure
  holds for the demo.
- Rates are Dec 2026 paid-tier list prices; the $100 credit covers
  the prototype, not a production rollout.
