"""Tests the agent and the API with a fake language model and the real database."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import agent, main
from app.agent import Plan, Reply
from app.database import reader, run_query


class FakeModel:
    reply = Reply(answer="a sentence", row=0, column="n")

    def __init__(self, *plans):
        self.plans = list(plans)
        self.messages = []

    def plan(self, messages):
        self.messages.append(messages)
        return self.plans.pop(0)

    def write(self, messages):
        return self.reply


def query(sql):
    return Plan(action="query", message="", sql=sql)


@pytest.fixture
def ask(monkeypatch):
    def run(question, *plans):
        model = FakeModel(*plans)
        graph = agent.build(model)
        monkeypatch.setattr(agent, "analyst", lambda: graph)
        response = TestClient(main.app).post("/api/ask", json={"question": question})
        assert response.status_code == 200
        assert set(response.json()) == {"answer", "value", "sql"}
        return response.json(), model
    return run


def test_number(ask):
    sql = "select count(*) as n from mart.dim_restaurant where ran_boost"
    result, _ = ask("How many restaurants ran Boost?", query(sql))
    assert result == {"answer": "a sentence", "value": 411, "sql": sql}


def test_label(ask):
    result, _ = ask("Which city is first?", query("select city from mart.dim_city order by city"))
    assert result["value"] == "Ahmedabad"


def test_value_is_the_cell_the_model_points_to(ask, monkeypatch):
    monkeypatch.setattr(FakeModel, "reply", Reply(answer="x", row=1, column="city"))
    result, _ = ask("?", query("select 1 as n, city from mart.dim_city order by city"))
    assert result["value"] == "Bengaluru"


def test_bad_pointer_falls_back_to_the_first_cell(ask, monkeypatch):
    monkeypatch.setattr(FakeModel, "reply", Reply(answer="x", row=99, column="nope"))
    result, _ = ask("?", query("select city, 1 as n from mart.dim_city order by city"))
    assert result["value"] == "Ahmedabad"


def test_clarify(ask):
    result, _ = ask("Which restaurant is best?",
                    Plan(action="clarify", message="Best by what?", sql=""))
    assert result == {"answer": "Best by what?", "value": None, "sql": ""}


def test_write_question_never_reaches_the_model(ask):
    result, model = ask("delete from orders")
    assert result["value"] is None and result["sql"] == "" and model.messages == []


def test_write_question_is_refused_without_a_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    agent.analyst.cache_clear()
    response = TestClient(main.app).post("/api/ask", json={"question": "drop table orders"})
    agent.analyst.cache_clear()
    assert response.status_code == 200 and response.json()["answer"] == agent.READ_ONLY


def test_blocked_sql_is_retried_with_the_error(ask):
    result, model = ask("How many?", query("delete from mart.dim_city"),
                        query("select count(*) as n from mart.dim_city"))
    assert result["value"] == 9
    assert "Only SELECT is allowed" in model.messages[1][-1][1]


def test_database_error_is_retried(ask):
    result, _ = ask("How many?", query("select nope as n from mart.dim_city"),
                    query("select count(*) as n from mart.dim_city"))
    assert result["value"] == 9


def test_gives_up_after_three_tries(ask):
    result, model = ask("How many?", *[query("select nope from mart.dim_city")] * 3)
    assert result["value"] is None and result["sql"] == "" and len(model.messages) == 3


def test_no_rows(ask):
    result, _ = ask("How many?", query("select city as n from mart.dim_city where city = 'Paris'"))
    assert result["value"] is None


def test_model_failure_gives_503(monkeypatch):
    monkeypatch.setattr(agent, "ask", lambda q: 1 / 0)
    assert TestClient(main.app).post("/api/ask", json={"question": "hi"}).status_code == 503


def test_connection_is_read_only():
    with pytest.raises(Exception, match="read-only"):
        with reader().connect() as conn:
            conn.execute(text("create table mart.should_not_exist (x int)"))


def test_percent_and_colon_in_sql():
    _, rows = run_query("select count(*) as n, '10:30' as t from mart.dim_city where city like 'P%'")
    assert rows == [{"n": 1, "t": "10:30"}]


def test_chart():
    rows = [{"city": "Pune", "tries": 9, "failed_pct": 1.0}, {"city": "Delhi", "tries": 8, "failed_pct": 2.0}]
    assert agent.chart(["city", "tries", "failed_pct"], rows, "failed_pct")["y"] == "failed_pct"
    assert agent.chart(["city", "tries", "failed_pct"], rows, "city")["y"] == "tries"
    assert agent.chart(["week_no", "gmv"], [{"week_no": 1, "gmv": 5.0}, {"week_no": 2, "gmv": 6.0}]) == {
        "type": "line", "x": "week_no", "y": "gmv"}
    assert agent.chart(["city", "n"], [{"city": "Pune", "n": 1}, {"city": "Delhi", "n": 2}])["type"] == "bar"
    assert agent.chart(["n"], [{"n": 1}]) is None
