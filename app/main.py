"""The web API.

    uvicorn app.main:app --reload
"""
import logging

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import agent

log = logging.getLogger("tomato")
app = FastAPI(title="Tomato Ads Analyst")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


def answer(question):
    try:
        return agent.ask(question)
    except Exception:
        log.exception("The analyst failed")
        raise HTTPException(503, "The analyst is not available right now. Please try again.")


@app.post("/api/ask")
def ask(body: Question):
    """The test hook from the brief. Returns exactly these three fields."""
    result = answer(body.question)
    return {key: result[key] for key in ("answer", "value", "sql")}


@app.post("/api/analyst")
def analyst(body: Question):
    """The same answer, plus the rows, the chart type and the status, for the web page."""
    return answer(body.question)


@app.get("/api/health")
def health():
    return {"ok": True}
