"""The AI analyst, as a LangGraph graph.

    screen -> plan -> check -> run -> write
                ^        |       |
                +--------+-------+   on an error, the plan is retried with the error message
"""
import json
import os
from functools import cached_property, lru_cache
from typing import Literal, TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app import guard
from app.database import run_query, table_columns
from app.semantic import load, system_prompt

MAX_ATTEMPTS = 3
READ_ONLY = "I can only read data, so I can't add, change or delete anything. I can answer questions about it."

WRITE_INSTRUCTIONS = """Answer the question using only the query result.
Give the number with its unit (INR, % or x) and say briefly how the metric is defined. Do not say that ads caused orders, unless the result comes from mart.boost_incrementality.
If the result is a list of weeks, months or days and the question does not name one, describe the overall pattern with the highest and lowest points.
If the result has ci_low and ci_high, give that 95% range too.

Then point to the one cell that is the headline answer. Use the first rule that fits:
- The question says Which or Who: the cell that identifies it (Pizza, Pune, week 21), never its metric or its change, even if the question also asks how much.
- The question asks why or what caused something: the number that shows the cause. The answer must name the cause.
- A change between two periods: the percentage change.
- One group compared with the rest: the number for the group named in the question.
- Two numbers asked for: the first one asked for.
- Anything else: the number asked for."""


class Plan(BaseModel):
    action: Literal["query", "clarify", "refuse"]
    message: str = Field(description="The question to ask back, or the reason for refusing. Empty for query.")
    sql: str = Field(description="One SELECT statement. Empty unless action is query.")


class Reply(BaseModel):
    answer: str = Field(description="The answer in one to three plain sentences.")
    row: int = Field(description="The number of the result row that holds the headline answer. The first row is 0.")
    column: str = Field(description="The result column that holds the headline answer.")


class State(TypedDict, total=False):
    question: str
    status: str
    sql: str
    error: str
    attempts: int
    columns: list
    rows: list
    answer: str
    value: float | int | str | bool | None
    headline: str


class OpenAIModel:
    """The only place that talks to the language model. Tests replace it with a fake."""

    @cached_property
    def chat(self):
        # Created on first use, so that refusing a write request works even without a key.
        if os.getenv("LANGSMITH_API_KEY"):
            os.environ.setdefault("LANGSMITH_TRACING", "true")
            os.environ.setdefault("LANGSMITH_PROJECT", "tomato-ads")
        name = os.getenv("OPENAI_MODEL", "gpt-4.1")
        # Temperature 0 makes answers more repeatable. Newer models don't accept it.
        options = {"temperature": 0} if name.startswith("gpt-4") else {}
        return ChatOpenAI(model=name, timeout=40, max_retries=2, **options)

    def plan(self, messages):
        return self.chat.with_structured_output(Plan).invoke(messages)

    def write(self, messages):
        return self.chat.with_structured_output(Reply).invoke(messages)


def build(model):
    def screen(state):
        if guard.asks_to_write(state["question"]):
            return {"status": "refused", "answer": READ_ONLY}
        return {"status": "open", "attempts": 0}

    def plan(state):
        messages = [("system", system_prompt()), ("user", state["question"])]
        if state.get("error"):
            messages.append(("user", f"Your last query failed.\nSQL: {state['sql']}\nError: {state['error']}\nFix it."))
        result = model.plan(messages)
        if result.action != "query":
            status = "clarify" if result.action == "clarify" else "refused"
            return {"status": status, "answer": result.message, "sql": ""}
        return {"status": "planned", "sql": result.sql, "error": "", "attempts": state["attempts"] + 1}

    def check(state):
        try:
            return {"sql": guard.check(state["sql"], set(table_columns())), "error": ""}
        except guard.QueryError as error:
            return {"error": str(error)}

    def run(state):
        try:
            columns, rows = run_query(state["sql"])
            return {"columns": columns, "rows": rows, "error": ""}
        except Exception as error:  # any database error goes back to the model
            return {"error": str(getattr(error, "orig", error))[:500]}

    def write(state):
        rows, columns = state["rows"], state["columns"]
        if not rows or all(value is None for row in rows for value in row.values()):
            return {"status": "answered", "value": None, "answer": "No data matches that question."}
        shown = dict(enumerate(rows[:30]))
        reply = model.write([
            ("system", WRITE_INSTRUCTIONS),
            ("user", f"Known findings: {json.dumps(load()['known_findings'])}\n"
                     f"Question: {state['question']}\nSQL: {state['sql']}\n"
                     f"Result ({len(rows)} rows, by row number): {json.dumps(shown, default=str)}"),
        ])
        # The model only points to a cell. The value itself always comes from the database.
        row = reply.row if reply.row in shown else 0
        column = reply.column if reply.column in columns else columns[0]
        return {"status": "answered", "value": rows[row][column], "answer": reply.answer, "headline": column}

    def give_up(state):
        return {"status": "failed", "sql": "", "value": None,
                "answer": "I couldn't write a working query for that. Please try asking it another way."}

    def retry_or(next_step):
        def route(state):
            if not state["error"]:
                return next_step
            return "plan" if state["attempts"] < MAX_ATTEMPTS else "give_up"
        return route

    graph = StateGraph(State)
    for name, node in [("screen", screen), ("plan", plan), ("check", check), ("run", run),
                       ("write", write), ("give_up", give_up)]:
        graph.add_node(name, node)
    graph.add_edge(START, "screen")
    graph.add_conditional_edges("screen", lambda s: "plan" if s["status"] == "open" else END, ["plan", END])
    graph.add_conditional_edges("plan", lambda s: "check" if s["status"] == "planned" else END, ["check", END])
    graph.add_conditional_edges("check", retry_or("run"), ["run", "plan", "give_up"])
    graph.add_conditional_edges("run", retry_or("write"), ["write", "plan", "give_up"])
    graph.add_edge("write", END)
    graph.add_edge("give_up", END)
    return graph.compile()


@lru_cache
def analyst():
    return build(OpenAIModel())


def ask(question):
    result = analyst().invoke({"question": question})
    return {
        "status": result["status"],
        "answer": result["answer"],
        "value": result.get("value"),
        "sql": result.get("sql", ""),
        "rows": result.get("rows", []),
        "chart": chart(result.get("columns", []), result.get("rows", []), result.get("headline")),
    }


def chart(columns, rows, headline=None):
    """Picks a line chart for time and a bar chart for categories, or None for a single number.

    It shows the headline column when that is a number, otherwise the first number."""
    if len(rows) < 2:
        return None
    numbers = [c for c in columns if isinstance(rows[0][c], (int, float)) and not isinstance(rows[0][c], bool)]
    time = [c for c in columns if c in ("week_no", "week_start", "month_start", "date", "order_date", "click_date")]
    labels = time or [c for c in columns if c not in numbers]
    values = [c for c in numbers if c not in time]
    if not labels or not values:
        return None
    return {"type": "line" if time else "bar", "x": labels[0], "y": headline if headline in values else values[0]}
