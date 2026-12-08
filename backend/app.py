"""FastAPI server for the 'Why Did It Move?' agent."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    from backend.agent import AgentError, run_agent
except ModuleNotFoundError:  # Allows running from inside backend/
    from agent import AgentError, run_agent

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = FastAPI(
    title="Why Did It Move? — Solana Token Move Agent",
    description="Conversational Solana token move explainer powered by CoinGecko data.",
    version="0.1.0",
)


class AskRequest(BaseModel):
    question: str


@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "mode": "live",
        "attribution": "Data by CoinGecko",
    }


@app.post("/api/ask")
def ask(payload: AskRequest) -> dict:
    try:
        return run_agent(payload.question)
    except AgentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# Serve the static vanilla frontend (no build step) at root.
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")