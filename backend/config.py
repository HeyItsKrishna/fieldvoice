









GEMINI_LIVE_MODEL_ID = "gemini-3.8-live"





GEMINI_LIVE_MODEL_FALLBACK = "gemini-4-live"








GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"



PLANT = "Hyderabad Plant — Unit 2 (synthetic)"
SUPERVISOR_NAME = "R. Sharma"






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
