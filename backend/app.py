import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent import FieldVoiceAgent, verify_live_model
from config import COST_RATES, GEMINI_LIVE_MODEL_ID, estimate_cost
from retrieval import AlloyDBRetriever, LocalRetriever

app = FastAPI(title="FieldVoice v0.2 (Vertex AI + AlloyDB)")

def _make_agent():
    if os.environ.get("ALLOYDB_HOST"):
        try:
            return FieldVoiceAgent(retriever=AlloyDBRetriever()), "alloydb"
        except Exception as e:
            print(f"AlloyDB retriever failed, falling back to local: {e}")
    return FieldVoiceAgent(retriever=LocalRetriever()), "local-tfidf"

agent, _RETRIEVER_NAME = _make_agent()
_LIVE_VERIFIED = verify_live_model()
FRONTEND = Path(__file__).parent.parent / "frontend"


class AskIn(BaseModel):
    query: str
    mode: str = "text"


class ConfirmIn(BaseModel):
    preview_id: str
    confirmed: bool


class CostIn(BaseModel):
    audio_minutes: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.2-live", "live_model": GEMINI_LIVE_MODEL_ID,
            "live_model_verified": _LIVE_VERIFIED,
            "retriever": _RETRIEVER_NAME, "docs": 24, "chunks": 96}


@app.get("/api/config")
def config():
    return {"live_model_id": GEMINI_LIVE_MODEL_ID, "live_model_verified": _LIVE_VERIFIED,
            "cost_rates": COST_RATES, "plant": "Hyderabad Plant — Unit 2 (synthetic)",
            "supervisor": "R. Sharma", "demo": True, "retriever": _RETRIEVER_NAME}


@app.post("/api/ask")
def ask(body: AskIn):
    if not body.query.strip():
        return {"ok": False, "error": "empty query"}
    try:
        return {"ok": True, **agent.ask(body.query)}
    except Exception as e:
        print(f"/api/ask retriever failed, falling back to local: {e}")
        fallback = FieldVoiceAgent(retriever=LocalRetriever())
        return {"ok": True, "fallback": "local-tfidf", **fallback.ask(body.query)}


@app.post("/api/confirm")
def confirm(body: ConfirmIn):
    return agent.confirm(body.preview_id, body.confirmed)


@app.get("/api/inventory")
def inventory(q: str = ""):
    return {"results": agent.inventory.lookup(q) if q else agent.inventory.parts}


@app.get("/api/inventory/{part_no}")
def inventory_one(part_no: str):
    p = agent.inventory.get(part_no)
    return {"result": p} if p else {"result": None, "error": f"unknown part {part_no}"}


@app.get("/api/tickets")
def tickets():
    return {"tickets": agent.tickets.list()}


@app.get("/api/tickets/{ticket_id}")
def ticket_one(ticket_id: str):
    t = agent.tickets.get(ticket_id)
    return {"ticket": t} if t else {"ticket": None, "error": f"unknown ticket {ticket_id}"}


@app.post("/api/cost")
def cost(body: CostIn):
    return estimate_cost(body.audio_minutes, body.input_tokens, body.output_tokens)


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
