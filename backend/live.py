"""WebSocket proxy: browser <-> Cloud Run <-> Vertex AI Gemini Live (native audio).

Browser protocol on /ws/live
  client -> server  binary : raw PCM16 mono 16 kHz little-endian mic audio (~40 ms frames)
                    text   : {"type":"text","text":"..."}           typed question
                             {"type":"confirm","preview_id":"pv-..","confirmed":true,"loto_ack":true}
                             {"type":"end"}
  server -> client  binary : raw PCM16 mono 24 kHz model audio
                    text   : {"type":"ready"|"transcript"|"interrupted"|"turn_complete"|"tool_call"|
                              "evidence"|"stock"|"action_preview"|"action_result"|"usage"|
                              "resume_handle"|"go_away"|"session_end"|"error", ...}
The browser never sees Google credentials: the SDK authenticates with the
Cloud Run service account (ADC).
"""
import asyncio
import json
import logging
import time
from urllib.parse import urlparse

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from config import (GOOGLE_CLOUD_PROJECT, LIVE_ALLOWED_ORIGINS, LIVE_ENABLED, LIVE_IDLE_SECONDS,
                    LIVE_LOCATION, LIVE_MAX_SESSION_SECONDS, LIVE_MAX_SESSIONS, LIVE_MINIMAL_CONFIG,
                    LIVE_MODEL, LIVE_VOICE, live_turn_cost)
from live_tools import LiveToolbox
from spoken import ScreenStream, screen_text
from prompts import LIVE_SYSTEM_INSTRUCTION, LIVE_TOOLS

log = logging.getLogger("fieldvoice.live")
logging.basicConfig(level=logging.INFO)

MAX_AUDIO_FRAME = 32_000           # bytes; 40 ms of 16 kHz PCM16 is 1,280
AUDIO_IN_MIME = "audio/pcm;rate=16000"

_client = None


def live_client():
    global _client
    if _client is None:
        _client = genai.Client(vertexai=True, project=GOOGLE_CLOUD_PROJECT, location=LIVE_LOCATION)
    return _client


def build_live_config(resume_handle=None):
    cfg = dict(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=LIVE_VOICE))),
        system_instruction=types.Content(parts=[types.Part(text=LIVE_SYSTEM_INSTRUCTION)]),
        tools=LIVE_TOOLS,
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )
    if not LIVE_MINIMAL_CONFIG:
        cfg.update(
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    # LOW start sensitivity: plant noise and speaker echo are less likely to
                    # count as the engineer starting to talk (false barge-in).
                    start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_LOW,
                    end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                    prefix_padding_ms=200,
                    silence_duration_ms=600,
                ),
                activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
            ),
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()),
            session_resumption=types.SessionResumptionConfig(handle=resume_handle),
        )
    return types.LiveConnectConfig(**cfg)


class _ClientEnded(Exception):
    pass


def _origin_ok(ws: WebSocket) -> bool:
    origin = ws.headers.get("origin")
    if not origin:
        return True                              # non-browser client (curl, tests)
    if origin in LIVE_ALLOWED_ORIGINS:
        return True
    host = ws.headers.get("host", "")
    return urlparse(origin).netloc == host


def _friendly(e: Exception) -> str:
    s = str(e)
    if "403" in s or "PERMISSION_DENIED" in s:
        return "Live voice is not permitted for this project (403). Using text mode."
    if "404" in s or "NOT_FOUND" in s:
        return "Live model not found in this region. Using text mode."
    if "429" in s or "RESOURCE_EXHAUSTED" in s:
        return "Live voice is busy (quota). Using text mode."
    return "Live voice disconnected. Using text mode."


class LiveBridge:
    def __init__(self, ws: WebSocket, agent, retriever_name):
        self.ws = ws
        # Codes on screen, plain words spoken (fix 24): transcripts go to the page in screen form
        # ("P one-oh-four" -> "P-104"); Kore's audio and what the tools and the confirm gate read are unchanged.
        self._screen_model, self._screen_user = ScreenStream(), ScreenStream()
        self.session = None
        self._send_lock = asyncio.Lock()
        self.toolbox = LiveToolbox(agent, retriever_name, self.send_json)
        self.tool_tasks = {}                 # function call id -> task
        self.started = time.monotonic()
        self.last_user_activity = time.monotonic()
        self.session_cost = 0.0
        self.turns = 0
        self.audio_in_bytes = 0
        self.audio_out_bytes = 0

    # ---------- browser I/O ----------
    async def send_json(self, obj):
        async with self._send_lock:
            await self.ws.send_text(json.dumps(obj, default=str))

    async def send_bytes(self, data):
        async with self._send_lock:
            await self.ws.send_bytes(data)

    async def send_safe(self, obj):
        try:
            await self.send_json(obj)
        except Exception:
            pass

    # ---------- lifecycle ----------
    async def run(self):
        resume = self.ws.query_params.get("resume") or None
        try:
            try:
                await self._connect_and_pump(resume)
            except (WebSocketDisconnect, _ClientEnded):
                raise
            except Exception as e:
                if resume and self.session is None:         # stale handle: start fresh once
                    log.warning("resume failed (%s); starting a fresh Live session", e)
                    await self._connect_and_pump(None)
                else:
                    raise
        except (WebSocketDisconnect, _ClientEnded):
            pass
        except Exception as e:
            log.exception("live session error")
            await self.send_safe({"type": "error", "fatal": True, "fallback": "text", "message": _friendly(e)})
        finally:
            self._log_summary()

    async def _connect_and_pump(self, handle):
        async with live_client().aio.live.connect(model=LIVE_MODEL, config=build_live_config(handle)) as session:
            self.session = session
            await self.send_json({"type": "ready", "model": LIVE_MODEL, "voice": LIVE_VOICE,
                                  "location": LIVE_LOCATION, "resumed": bool(handle),
                                  "max_seconds": LIVE_MAX_SESSION_SECONDS})
            await self._pump()

    async def _pump(self):
        tasks = [asyncio.create_task(self._upstream(), name="upstream"),
                 asyncio.create_task(self._downstream(), name="downstream"),
                 asyncio.create_task(self._watchdog(), name="watchdog")]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        tool_tasks = list(self.tool_tasks.values())
        for t in tool_tasks:
            t.cancel()
        await asyncio.gather(*pending, *tool_tasks, return_exceptions=True)
        for t in done:
            exc = t.exception()
            if exc is not None:
                raise exc

    async def _watchdog(self):
        while True:
            await asyncio.sleep(5)
            now = time.monotonic()
            if now - self.started > LIVE_MAX_SESSION_SECONDS:
                await self.send_safe({"type": "session_end", "reason": "max_duration"})
                raise _ClientEnded()
            if now - self.last_user_activity > LIVE_IDLE_SECONDS and not self.toolbox.human_busy():
                await self.send_safe({"type": "session_end", "reason": "idle"})
                raise _ClientEnded()

    # ---------- browser -> Gemini ----------
    async def _upstream(self):
        while True:
            msg = await self.ws.receive()
            if msg["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(msg.get("code", 1000))
            data = msg.get("bytes")
            if data is not None:
                if 0 < len(data) <= MAX_AUDIO_FRAME:
                    self.audio_in_bytes += len(data)
                    await self.session.send_realtime_input(
                        audio=types.Blob(data=data, mime_type=AUDIO_IN_MIME))
                continue
            text = msg.get("text")
            if not text:
                continue
            try:
                m = json.loads(text)
            except ValueError:
                continue
            kind = m.get("type")
            if kind == "text":
                q = str(m.get("text", ""))[:1000].strip()
                if q:
                    self.last_user_activity = time.monotonic()
                    self.toolbox.note_user_speech(q)
                    await self.send_json({"type": "transcript", "role": "user", "text": screen_text(q), "final": True,
                                          "typed": True})
                    await self.session.send_realtime_input(text=q)
            elif kind == "confirm":
                note = await self.toolbox.ui_confirm(str(m.get("preview_id", "")),
                                                     bool(m.get("confirmed")), bool(m.get("loto_ack")))
                if note:
                    await self.session.send_realtime_input(text=note)
            elif kind == "note":
                # A screen event for the model (session ending, handover). Not the engineer's words,
                # so it is NOT added to the transcript the confirm gate reads.
                note = str(m.get("text", ""))[:600].strip()
                if note:
                    await self.session.send_realtime_input(text=f"[Screen note, not spoken by the engineer: {note}]")
            elif kind == "handover_facts":
                self.toolbox.set_handover_facts(m.get("say", ""))
            elif kind == "job_resume":                # the page's record of a running checklist, after a reconnect
                note = await self.toolbox.resume_job(m.get("job"))
                if note:
                    await self.session.send_realtime_input(text=note)
            elif kind == "job":
                note = await self.toolbox.ui_job(str(m.get("cmd", "")))
                if note:
                    await self.session.send_realtime_input(text=note)
            elif kind == "end":
                raise _ClientEnded()

    # ---------- Gemini -> browser ----------
    async def _downstream(self):
        while True:                                  # receive() ends after each turn; keep going
            async for msg in self.session.receive():
                await self._handle(msg)

    async def _send_transcript(self, role, text, final):
        if text:
            await self.send_json({"type": "transcript", "role": role, "text": text, "final": final})

    async def _flush_screen(self, model=True, user=True):
        if user:
            await self._send_transcript("user", self._screen_user.flush(), True)
        if model:
            await self._send_transcript("model", self._screen_model.flush(), True)

    async def _handle(self, msg: types.LiveServerMessage):
        sc = msg.server_content
        if sc is not None:
            if sc.model_turn and sc.model_turn.parts:
                for part in sc.model_turn.parts:
                    if part.inline_data and part.inline_data.data:
                        self.audio_out_bytes += len(part.inline_data.data)
                        await self.send_bytes(part.inline_data.data)
            if sc.input_transcription and sc.input_transcription.text:
                self.last_user_activity = time.monotonic()
                self.toolbox.note_user_speech(sc.input_transcription.text)        # the gate reads the raw words
                fin = bool(sc.input_transcription.finished)
                await self._send_transcript("user", self._screen_user.feed(sc.input_transcription.text, fin), fin)
            if sc.output_transcription and sc.output_transcription.text:
                await self._flush_screen(model=False)                # the engineer's turn is over
                fin = bool(sc.output_transcription.finished)
                await self._send_transcript("model", self._screen_model.feed(sc.output_transcription.text, fin), fin)
            if sc.interrupted:
                await self._flush_screen()
                self.toolbox.mark_readback_done()
                await self.send_json({"type": "interrupted"})
            if sc.turn_complete:
                await self._flush_screen()
                self.turns += 1
                self.toolbox.mark_readback_done()
                await self.send_json({"type": "turn_complete"})

        if msg.tool_call and msg.tool_call.function_calls:
            await self._flush_screen()                   # text before a tool call stays ahead of its card
            # Run in a task: confirm_action waits for the engineer's transcribed "yes",
            # which arrives through this same receive loop.
            for fc in msg.tool_call.function_calls:
                task = asyncio.create_task(self._run_tool(fc))
                self.tool_tasks[fc.id or fc.name] = task
                task.add_done_callback(lambda _t, k=fc.id or fc.name: self.tool_tasks.pop(k, None))

        if msg.tool_call_cancellation and msg.tool_call_cancellation.ids:
            for cid in msg.tool_call_cancellation.ids:
                t = self.tool_tasks.pop(cid, None)
                if t:
                    t.cancel()
            await self.send_json({"type": "tool_cancelled", "ids": list(msg.tool_call_cancellation.ids)})

        if msg.usage_metadata:
            c = live_turn_cost(msg.usage_metadata)
            self.session_cost += c["cost_usd"]
            self.toolbox.session_cost = self.session_cost
            await self.send_json({"type": "usage", "turn": c, "session_cost_usd": round(self.session_cost, 6),
                                  "measured": True})

        if msg.session_resumption_update:
            u = msg.session_resumption_update
            if u.resumable and u.new_handle:
                await self.send_json({"type": "resume_handle", "handle": u.new_handle})

        if msg.go_away:
            await self.send_json({"type": "go_away", "time_left": str(msg.go_away.time_left)})

    async def _run_tool(self, fc):
        args = dict(fc.args or {})
        await self.send_safe({"type": "tool_call", "name": fc.name, "args": args})
        result = await self.toolbox.dispatch(fc.name, args)
        await self.session.send_tool_response(function_responses=[
            types.FunctionResponse(id=fc.id, name=fc.name, response=result)])

    def _log_summary(self):
        log.info(json.dumps({
            "event": "live_session_end", "seconds": round(time.monotonic() - self.started, 1),
            "turns": self.turns, "cost_usd": round(self.session_cost, 6),
            "audio_in_s": round(self.audio_in_bytes / 32000, 1),
            "audio_out_s": round(self.audio_out_bytes / 48000, 1)}))


def make_live_router(agent, retriever_name):
    router = APIRouter()
    sem = asyncio.Semaphore(LIVE_MAX_SESSIONS)
    active = {"n": 0}

    @router.get("/api/live/status")
    def live_status():
        return {"enabled": LIVE_ENABLED, "model": LIVE_MODEL, "location": LIVE_LOCATION,
                "voice": LIVE_VOICE, "active_sessions": active["n"], "max_sessions": LIVE_MAX_SESSIONS}

    @router.websocket("/ws/live")
    async def live_ws(ws: WebSocket):
        if not _origin_ok(ws):
            await ws.close(code=1008)
            return
        await ws.accept()
        if not LIVE_ENABLED:
            await ws.send_text(json.dumps({"type": "error", "fatal": True, "fallback": "text",
                                           "message": "Live voice is switched off. Using text mode."}))
            await ws.close()
            return
        if sem.locked():
            await ws.send_text(json.dumps({"type": "error", "fatal": True, "fallback": "text",
                                           "message": "Live voice is busy. Using text mode."}))
            await ws.close()
            return
        async with sem:
            active["n"] += 1
            try:
                await LiveBridge(ws, agent, retriever_name).run()
            finally:
                active["n"] -= 1
                try:
                    await ws.close()
                except Exception:
                    pass

    return router
