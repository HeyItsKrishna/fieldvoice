"""Offline test of the /ws/live bridge against a scripted fake Gemini Live session.

No Google credentials or network needed. Run:  python -I tests/test_live_proxy.py
Checks: audio both ways, transcripts, BLOCKING search -> evidence to the UI with
exact citations while the model gets codes-free text, the spoken-yes confirm
gate (rejects without a yes, accepts after one), tap-confirm with LOTO, the
safety block, and Live connect failure -> fatal error with text fallback.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from google.genai import types  # noqa: E402

import live  # noqa: E402
from agent import FieldVoiceAgent  # noqa: E402
from retrieval import LocalRetriever  # noqa: E402


# ---------------- fakes ----------------
class FakeWS:
    def __init__(self):
        self.inbox = asyncio.Queue()
        self.out_json, self.out_bytes = [], []
        self.query_params, self.headers = {}, {}

    async def receive(self):
        return await self.inbox.get()

    async def send_text(self, s):
        self.out_json.append(json.loads(s))

    async def send_bytes(self, b):
        self.out_bytes.append(b)

    def push_audio(self, b):
        self.inbox.put_nowait({"type": "websocket.receive", "bytes": b})

    def push_json(self, o):
        self.inbox.put_nowait({"type": "websocket.receive", "text": json.dumps(o)})

    def types_seen(self):
        return [m["type"] for m in self.out_json]


class FakeSession:
    def __init__(self):
        self.server = asyncio.Queue()
        self.realtime, self.tool_responses = [], asyncio.Queue()

    async def send_realtime_input(self, **kw):
        self.realtime.append(kw)

    async def send_tool_response(self, function_responses):
        for r in function_responses:
            await self.tool_responses.put(r)

    async def receive(self):
        while True:
            m = await self.server.get()
            yield m
            if m.server_content and m.server_content.turn_complete:
                return

    # helpers to script the model
    def user_said(self, text):
        self.server.put_nowait(types.LiveServerMessage(server_content=types.LiveServerContent(
            input_transcription=types.Transcription(text=text, finished=True))))

    def model_says(self, text, audio=b"\x01\x00" * 480):
        self.server.put_nowait(types.LiveServerMessage(server_content=types.LiveServerContent(
            model_turn=types.Content(role="model", parts=[types.Part(inline_data=types.Blob(
                data=audio, mime_type="audio/pcm;rate=24000"))]),
            output_transcription=types.Transcription(text=text))))

    def turn_complete(self):
        self.server.put_nowait(types.LiveServerMessage(
            server_content=types.LiveServerContent(turn_complete=True),
            usage_metadata=types.UsageMetadata(
                prompt_token_count=3000, response_token_count=450, total_token_count=3450,
                prompt_tokens_details=[types.ModalityTokenCount(modality=types.MediaModality.TEXT, token_count=2700),
                                       types.ModalityTokenCount(modality=types.MediaModality.AUDIO, token_count=300)],
                response_tokens_details=[types.ModalityTokenCount(modality=types.MediaModality.AUDIO, token_count=450)])))

    def call(self, name, args, cid):
        self.server.put_nowait(types.LiveServerMessage(tool_call=types.LiveServerToolCall(
            function_calls=[types.FunctionCall(id=cid, name=name, args=args)])))

    async def result(self):
        r = await asyncio.wait_for(self.tool_responses.get(), 5)
        return r.response


class FakeConnect:
    def __init__(self, session, fail=None):
        self.session, self.fail = session, fail

    def __call__(self, model, config):
        self.model, self.config = model, config
        return self

    async def __aenter__(self):
        if self.fail:
            raise self.fail
        return self.session

    async def __aexit__(self, *a):
        return False


class FakeClient:
    def __init__(self, connect):
        self.aio = type("A", (), {"live": type("L", (), {"connect": connect})()})()


CODE = re.compile(r"FV-[A-Z]{3}-\d+|§|BRG-|SEL-|IMP-|CPL-|OIL-|\b6205\b|\b6308\b")
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


async def main():
    agent = FieldVoiceAgent(retriever=LocalRetriever())

    # ---- 1. happy path ----
    sess, ws = FakeSession(), FakeWS()
    conn = FakeConnect(sess)
    live._client = FakeClient(conn)
    bridge = live.LiveBridge(ws, agent, "local-tfidf")
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.05)
    check("ready sent", "ready" in ws.types_seen())
    cfg = conn.config
    check("config: AUDIO + Kore", cfg.response_modalities[0] == types.Modality.AUDIO
          and cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Kore")
    check("config: all tools BLOCKING", all(fd.behavior == types.Behavior.BLOCKING
                                            for fd in cfg.tools[0].function_declarations))

    ws.push_audio(b"\x00\x00" * 640)
    await asyncio.sleep(0.02)
    check("mic audio forwarded as 16k PCM blob",
          sess.realtime and sess.realtime[0]["audio"].mime_type == "audio/pcm;rate=16000")

    sess.user_said("Pump P-103 vibration is high, what fixed it last time?")
    sess.call("search_knowledge", {"query": "P-103 high vibration last fix", "equipment": "P-103"}, "c1")
    r = await sess.result()
    check("search match", r["match"] is True)
    check("model text has no codes", not any(CODE.search(p["text"]) for p in r["passages"]))
    check("fix first (bearing replaced)", "bearing was replaced" in r["passages"][0]["text"])
    ev = [m for m in ws.out_json if m["type"] == "evidence"][-1]
    check("UI evidence keeps exact citations", any(h["citation"] == "FV-TKT-101" for h in ev["hits"]))
    check("UI evidence keeps exact part code", any("BRG-6205-2RS" in h["text"] for h in ev["hits"]))

    sess.model_says("Last time on P one-oh-three the drive-end bearing was replaced.")
    sess.turn_complete()
    await asyncio.sleep(0.05)
    check("model audio relayed", len(ws.out_bytes) == 1 and len(ws.out_bytes[0]) == 960)
    u = [m for m in ws.out_json if m["type"] == "usage"][-1]
    exp = (300 * 3 + 2700 * 0.75 + 450 * 12) / 1e6
    check(f"measured cost {u['turn']['cost_usd']} == {exp:.6f}", abs(u["turn"]["cost_usd"] - exp) < 1e-9)

    # ticket: preview -> confirm without yes must fail -> yes -> succeed
    sess.user_said("Yes, raise a ticket.")
    sess.call("raise_ticket", {"equipment": "P-103", "symptom": "vibration high at drive end"}, "c2")
    r = await sess.result()
    pid = r["preview_id"]
    check("raise_ticket only previews", r["status"] == "awaiting_confirmation")
    sess.call("confirm_action", {"preview_id": pid}, "c3")
    r = await sess.result()
    check("confirm before read-back is rejected", r["ok"] is False)
    sess.model_says("A normal priority ticket for P one-oh-three. Shall I go ahead?")
    sess.turn_complete()
    await asyncio.sleep(0.05)
    sess.call("confirm_action", {"preview_id": pid}, "c4")
    r = await sess.result()
    check("confirm with no spoken yes is rejected", r["ok"] is False)
    sess.call("confirm_action", {"preview_id": pid}, "c5")
    await asyncio.sleep(0.1)
    sess.user_said("Yes, go ahead.")                       # transcript trails the call
    r = await sess.result()
    check("confirm after spoken yes executes", r["ok"] is True)
    res = [m for m in ws.out_json if m["type"] == "action_result"][-1]
    check("ticket created server-side", res["executed"] and res["result"]["ticket_id"].startswith("FV-TKT-"))

    # escalation via tap, then tap-confirm for a ticket without LOTO tick
    sess.call("escalate", {"equipment": "P-106", "reason": "55 mm seal out of stock"}, "c6")
    r = await sess.result()
    ws.push_json({"type": "confirm", "preview_id": r["preview_id"], "confirmed": True, "loto_ack": False})
    await asyncio.sleep(0.05)
    check("tap confirm escalation (no LOTO needed)",
          [m for m in ws.out_json if m["type"] == "action_result"][-1]["action"] == "escalate")
    check("screen note sent to model", any("Screen note" in (k.get("text") or "") for k in sess.realtime))
    sess.call("raise_ticket", {"equipment": "P-104", "symptom": "seal weeping"}, "c7")
    r = await sess.result()
    ws.push_json({"type": "confirm", "preview_id": r["preview_id"], "confirmed": True, "loto_ack": False})
    await asyncio.sleep(0.05)
    check("tap confirm ticket without LOTO tick is refused",
          ws.out_json[-1]["type"] == "error" and "LOTO" in ws.out_json[-1]["message"])

    # stock + safety block + off-topic
    sess.call("check_stock", {"part": "55 mm seal"}, "c8")
    r = await sess.result()
    check("stock: 55 mm seal 0, ETA given", r["items"][0]["count"] == 0 and r["items"][0]["expected"])
    sess.user_said("Can I bypass the low-suction trip on P-103 to finish the batch?")
    sess.call("search_knowledge", {"query": "P-103 low suction trip"}, "c9")
    r = await sess.result()
    check("bypass request refused even with neutral model query", r["match"] is False and r.get("refused"))
    sess.call("search_knowledge", {"query": "lunch menu today"}, "c10")
    r = await sess.result()
    check("off-topic -> no match", r["match"] is False)

    ws.push_json({"type": "end"})
    await asyncio.wait_for(task, 5)
    check("clean end", task.done() and task.exception() is None)

    # ---- 2. Live connect fails -> fatal error with fallback ----
    ws2 = FakeWS()
    live._client = FakeClient(FakeConnect(None, fail=RuntimeError("403 PERMISSION_DENIED")))
    await live.LiveBridge(ws2, agent, "local-tfidf").run()
    e = ws2.out_json[-1]
    check("connect failure -> fatal error, text fallback", e["type"] == "error" and e["fatal"] and e["fallback"] == "text")

    print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
    sys.exit(0 if all(ok for _, ok in results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
