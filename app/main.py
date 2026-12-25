"""The web API.

    uvicorn app.main:app --reload
"""
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import agent, dashboard

WEB = Path(__file__).parent / "web"
log = logging.getLogger("tomato")
app = FastAPI(title="Tomato Ads Analytics")
app.mount("/static", StaticFiles(directory=WEB), name="static")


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


@app.get("/api/dashboard/ads")
def ads(city: str | None = None):
    if city and city not in dashboard.cities():
        raise HTTPException(404, "There is no such city.")
    return dashboard.ads(city or None)


@app.get("/api/dashboard/effect")
def effect():
    return dashboard.effect()


@app.get("/api/dashboard/alerts")
def alerts():
    return {"alerts": dashboard.alerts(), "daily": dashboard.incident()}


@app.get("/api/dashboard/restaurants")
def restaurants():
    return dashboard.advertisers()


@app.get("/api/dashboard/restaurants/{restaurant_id}")
def restaurant(restaurant_id: str):
    result = dashboard.restaurant(restaurant_id)
    if result is None:
        raise HTTPException(404, "There is no such advertiser.")
    return result


@app.get("/", include_in_schema=False)
def ads_page():
    return FileResponse(WEB / "ads.html")


@app.get("/restaurant", include_in_schema=False)
def restaurant_page():
    return FileResponse(WEB / "restaurant.html")


@app.get("/ask", include_in_schema=False)
def ask_page():
    return FileResponse(WEB / "ask.html")
