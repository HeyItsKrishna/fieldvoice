









# ---- Single source of truth (fix 18) ------------------------------------------
# Every setting below reads an environment variable first and falls back to the default shown.
# Nothing else in the code types these values: backend modules import them, and the page gets them
# injected by app.py when it serves "/". The plant, people, parts and documents are synthetic.
import os as _os


def _env(name, default):
    v = _os.environ.get(name)
    return v if v not in (None, "") else default


# Models. The deploy sets LIVE_MODEL, so it wins over GEMINI_LIVE_MODEL_ID; both win over the default.
GEMINI_LIVE_MODEL_ID = _env("LIVE_MODEL", _env("GEMINI_LIVE_MODEL_ID", "gemini-3.8-live"))
GEMINI_LIVE_MODEL_FALLBACK = _env("LIVE_MODEL_FALLBACK", _env("GEMINI_LIVE_MODEL_FALLBACK", "gemini-4-live"))
GEMINI_EMBEDDING_MODEL = _env("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")

# Plant facts shown on screen, in the PDF, in Kore's instructions and in the tool replies.
PLANT_SITE = _env("FV_PLANT_SITE", "Hyderabad Plant")
PLANT_UNIT = _env("FV_PLANT_UNIT", "Unit 2")
PLANT_AREA = _env("FV_PLANT_AREA", "Packaging & Utilities")
STORE_BAY = _env("FV_STORE_BAY", "Bay 3")
SUPERVISOR_NAME = _env("FV_SUPERVISOR_NAME", "R. Sharma")
SUPERVISOR_ROLE = _env("FV_SUPERVISOR_ROLE", "Shift Supervisor")
# How Kore says the supervisor's name in the exact Hindi and Telugu escalation lines. Change these with the name.
SUPERVISOR_NAME_HI = _env("FV_SUPERVISOR_NAME_HI", "आर. शर्मा")
SUPERVISOR_NAME_TE = _env("FV_SUPERVISOR_NAME_TE", "ఆర్. శర్మ")
PLANT = f"{PLANT_SITE} — {PLANT_UNIT} (synthetic)"






COST_RATES = {
    "live_audio_input_usd_per_min": 0.005,
    "live_audio_output_usd_per_min": 0.018,
    "live_audio_input_usd_per_mtok": 3.00,
    "live_audio_output_usd_per_mtok": 12.00,
    "input_usd_per_mtok": 0.75,
    "output_usd_per_mtok": 4.50,
    "embedding_usd_per_mtok": 0.15,
    "embedding_batch_usd_per_mtok": 0.075,
    "currency": "USD",


    "live_audio_usd_per_min": None,
}









DEMO_QUERY_EXAMPLE = {
    "audio_input_minutes": 0.20,
    "audio_output_minutes": 0.30,
    "input_tokens": 2500,
    "output_tokens": 300,
    "expected_cost_usd": 0.0096,
}


def estimate_cost(audio_minutes=0.0, input_tokens=0, output_tokens=0,
                  audio_input_minutes=None, audio_output_minutes=None):
    r = COST_RATES
    in_min = audio_input_minutes if audio_input_minutes is not None else audio_minutes
    out_min = audio_output_minutes if audio_output_minutes is not None else 0.0
    audio_in = in_min * r["live_audio_input_usd_per_min"]
    audio_out = out_min * r["live_audio_output_usd_per_min"]
    text_in = input_tokens / 1e6 * r["input_usd_per_mtok"]
    text_out = output_tokens / 1e6 * r["output_usd_per_mtok"]
    cost = audio_in + audio_out + text_in + text_out
    return {"cost_usd": round(cost, 4), "rates_tbd": False,
            "formula": "audio_in_min * 0.005 + audio_out_min * 0.018 + input_tokens/1e6 * 0.75 + output_tokens/1e6 * 4.50",
            "breakdown": {"audio_in_usd": round(audio_in, 4),
                          "audio_out_usd": round(audio_out, 4),
                          "text_in_usd": round(text_in, 4),
                          "text_out_usd": round(text_out, 4)},
            "inputs": {"audio_input_minutes": in_min, "audio_output_minutes": out_min,
                       "input_tokens": input_tokens, "output_tokens": output_tokens}}


# ---- Gemini Live (native audio) -------------------------------------------
# Vertex AI only, auth via the Cloud Run service account (ADC). No API keys.
# gemini-3.8-live is not offered in asia-southeast1, so the Live client uses
# its own location while the app, AlloyDB and embeddings stay where they are.
GOOGLE_CLOUD_PROJECT = _os.environ.get("GOOGLE_CLOUD_PROJECT", "fieldvoice-prototype")
LIVE_ENABLED = _os.environ.get("LIVE_ENABLED", "1") == "1"
LIVE_LOCATION = _os.environ.get("LIVE_LOCATION", "us-central1")
LIVE_MODEL = GEMINI_LIVE_MODEL_ID                 # one resolved value (LIVE_MODEL env already applied above)
LIVE_VOICE = _os.environ.get("LIVE_VOICE", "Kore")
LIVE_MINIMAL_CONFIG = _os.environ.get("LIVE_MINIMAL_CONFIG", "0") == "1"   # debug: drop VAD/compression/resumption
LIVE_MAX_SESSIONS = int(_os.environ.get("LIVE_MAX_SESSIONS", "4"))          # per Cloud Run instance
LIVE_MAX_SESSION_SECONDS = int(_os.environ.get("LIVE_MAX_SESSION_SECONDS", "600"))
LIVE_IDLE_SECONDS = int(_os.environ.get("LIVE_IDLE_SECONDS", "120"))
LIVE_ALLOWED_ORIGINS = [o.strip() for o in _os.environ.get("LIVE_ALLOWED_ORIGINS", "").split(",") if o.strip()]


def live_turn_cost(usage):
    """USD for one Live usage_metadata message, split by modality (gemini-3.8-live rates)."""
    r = COST_RATES
    def by_modality(details):
        out = {"AUDIO": 0, "TEXT": 0}
        for d in details or []:
            m = getattr(getattr(d, "modality", None), "name", str(getattr(d, "modality", "")))
            if m in out:
                out[m] += d.token_count or 0
            else:
                out["TEXT"] += d.token_count or 0
        return out
    pin = by_modality(getattr(usage, "prompt_tokens_details", None))
    pout = by_modality(getattr(usage, "response_tokens_details", None))
    if not any(pin.values()):
        pin["TEXT"] = usage.prompt_token_count or 0
    if not any(pout.values()):
        pout["AUDIO"] = usage.response_token_count or 0
    cost = (pin["AUDIO"] * r["live_audio_input_usd_per_mtok"] + pin["TEXT"] * r["input_usd_per_mtok"]
            + pout["AUDIO"] * r["live_audio_output_usd_per_mtok"] + pout["TEXT"] * r["output_usd_per_mtok"]) / 1e6
    return {"in_audio_tokens": pin["AUDIO"], "in_text_tokens": pin["TEXT"],
            "out_audio_tokens": pout["AUDIO"], "out_text_tokens": pout["TEXT"],
            "total_tokens": usage.total_token_count or 0, "cost_usd": round(cost, 6)}
