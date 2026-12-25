"""The dashboard numbers must agree with the 15 answers."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def get(url):
    reply = client.get(url)
    assert reply.status_code == 200
    return reply.json()


def test_totals_match_the_15_answers():
    total = get("/api/dashboard/ads")["total"]
    assert total["advertisers"] == 411
    assert total["spend"] == pytest.approx(7774394.02)
    assert total["ctr"] == pytest.approx(2.29, abs=0.005)
    assert total["conversion"] == pytest.approx(5.25, abs=0.005)
    assert total["roas"] == pytest.approx(3.12, abs=0.005)


def test_cities_add_up_to_the_total():
    total = get("/api/dashboard/ads")["total"]
    cities = [row["name"] for row in get("/api/dashboard/ads")["cities"]]
    assert sum(get(f"/api/dashboard/ads?city={c}")["total"]["clicks"] for c in cities) == total["clicks"]


def test_only_the_kolkata_incident_is_flagged():
    alerts = get("/api/dashboard/alerts")["alerts"]
    assert {a["city"] for a in alerts} == {"Kolkata"}
    assert [a["order_date"] for a in alerts] == [f"2026-08-{day}" for day in range(24, 30)]


def test_restaurant_page_numbers():
    advertisers = get("/api/dashboard/restaurants")
    assert len(advertisers) == 411
    top = get("/api/dashboard/restaurants/RCHE093")
    assert top["total"]["spend"] == pytest.approx(40783.67)
    assert len(top["weekly"]) == 26


@pytest.mark.parametrize("url", ["/api/dashboard/ads?city=Paris", "/api/dashboard/restaurants/nothing"])
def test_unknown_names_are_not_found(url):
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("url", ["/", "/restaurant", "/ask", "/static/charts.js", "/static/style.css", "/static/readout.pdf", "/static/report.pdf"])
def test_pages_load(url):
    assert client.get(url).status_code == 200
