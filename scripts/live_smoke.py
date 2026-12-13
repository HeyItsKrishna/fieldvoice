"""Step-1 smoke test: can this project open a Vertex AI Live session with the EXACT
production config (model, region, Kore voice, BLOCKING tools, VAD, transcription)?

Run from the repo root in Cloud Shell (ADC = your user) or anywhere with ADC:
    export GOOGLE_CLOUD_PROJECT=<project-id>
    pip install -r backend/requirements.txt
    python scripts/live_smoke.py
Pass = prints a model transcript, at least one search_knowledge call with
match true, a usage line, and writes /tmp/fieldvoice_smoke.wav (24 kHz) you can
play. Uses the local TF-IDF retriever, so no AlloyDB access is needed.
"""
import asyncio
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from google.genai import types  # noqa: E402

from agent import FieldVoiceAgent  # noqa: E402
from config import LIVE_LOCATION, LIVE_MODEL, GOOGLE_CLOUD_PROJECT, live_turn_cost  # noqa: E402
from live import build_live_config, live_client  # noqa: E402
from live_tools import LiveToolbox  # noqa: E402
from retrieval import LocalRetriever  # noqa: E402

QUESTION = "Pump P-103 vibration is high. What fixed it last time?"


async def main():
    print(f"project={GOOGLE_CLOUD_PROJECT} location={LIVE_LOCATION} model={LIVE_MODEL}")
    events = []

    async def emit(o):
        events.append(o)

    tb = LiveToolbox(FieldVoiceAgent(retriever=LocalRetriever()), "local-tfidf", emit)
    audio = bytearray()
    t0 = time.monotonic()
    first_audio = None
    async with live_client().aio.live.connect(model=LIVE_MODEL, config=build_live_config()) as s:
        print(f"connected in {time.monotonic() - t0:.2f}s")
        tb.note_user_speech(QUESTION)
        t_ask = time.monotonic()
        await s.send_realtime_input(text=QUESTION)
        turns = 0
        while turns < 1:
            async for m in s.receive():
                sc = m.server_content
                if sc and sc.model_turn:
                    for p in sc.model_turn.parts or []:
                        if p.inline_data and p.inline_data.data:
                            first_audio = first_audio or time.monotonic()
                            audio += p.inline_data.data
                if sc and sc.output_transcription and sc.output_transcription.text:
                    print("MODEL:", sc.output_transcription.text)
                if m.tool_call:
                    for fc in m.tool_call.function_calls:
                        r = await tb.dispatch(fc.name, dict(fc.args or {}))
                        print(f"TOOL {fc.name}({dict(fc.args or {})}) -> match={r.get('match')}")
                        await s.send_tool_response(function_responses=[
                            types.FunctionResponse(id=fc.id, name=fc.name, response=r)])
                if m.usage_metadata:
                    print("USAGE:", live_turn_cost(m.usage_metadata))
                if sc and sc.turn_complete:
                    turns += 1
    if first_audio:
        print(f"time to first audio after question: {first_audio - t_ask:.2f}s")
    out = "/tmp/fieldvoice_smoke.wav"
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(bytes(audio))
    print(f"wrote {out}: {len(audio) / 48000:.1f}s of audio")
    ok = audio and any(e["type"] == "evidence" and e["match"] for e in events)
    print("SMOKE", "PASS" if ok else "FAIL (no audio or no grounded search)")


if __name__ == "__main__":
    asyncio.run(main())
