"""Checks every query before it runs. Only a single SELECT on the mart tables is allowed."""
import re

import sqlglot
from sqlglot import exp

# Functions sqlglot does not know by name are blocked unless listed here.
# This stops things like pg_sleep, pg_read_file, set_config and dblink.
EXTRA_FUNCTIONS = {"to_char", "make_date", "width_bucket", "age", "percent_rank", "cume_dist"}

WRITE_SQL = re.compile(
    r"\b(drop|truncate|alter|create)\s+(table|view|schema|database|index|role|user)\b"
    r"|\bdelete\s+from\b|\binsert\s+into\b|\bupdate\s+[\w.]+\s+set\b|\bgrant\s+\w+\s+(on|to)\b",
    re.IGNORECASE,
)


class QueryError(Exception):
    """The query is not allowed. The message says why, so that the AI can fix it."""


def asks_to_write(question):
    """True if the question itself contains a write statement."""
    return bool(WRITE_SQL.search(question))


def check_fan_out(tree):
    """Blocks joining a fact table to data from another fact table, which repeats rows and inflates sums."""
    ctes = {cte.alias_or_name.lower(): cte.this for cte in tree.find_all(exp.CTE)}

    def facts_in(node, seen=()):
        found = set()
        for table in node.find_all(exp.Table):
            name = table.name.lower()
            if table.db and name.startswith("fct_"):
                found.add(name)
            elif name in ctes and name not in seen:
                found |= facts_in(ctes[name], (*seen, name))
        return found

    for select in tree.find_all(exp.Select):
        source = select.args.get("from_") or select.args.get("from")
        if source is None:
            continue
        sources = [source.this] + [join.this for join in select.args.get("joins") or []]
        reads_fact_directly = any(
            isinstance(s, exp.Table) and s.db and s.name.lower().startswith("fct_") for s in sources)
        facts = set().union(*(facts_in(s) for s in sources))
        if reads_fact_directly and len(facts) > 1:
            raise QueryError(
                f"This joins {' and '.join(sorted(facts))}, which repeats rows and inflates the totals. "
                "Total each fact table in its own subquery first, down to one row per group, then join the totals.")


def check(query, allowed_tables):
    """Returns the query without a trailing semicolon, or raises QueryError."""
    try:
        statements = [s for s in sqlglot.parse(query, read="postgres") if s is not None]
    except sqlglot.errors.SqlglotError as error:
        raise QueryError(f"The SQL could not be read: {error}") from error
    if len(statements) != 1:
        raise QueryError("Send exactly one statement.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        raise QueryError("Only SELECT is allowed.")
    for kind in (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop,
                 exp.Alter, exp.Command, exp.Into, exp.Lock):
        if tree.find(kind):
            raise QueryError("Only reading data is allowed.")

    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if isinstance(table.this, exp.Func):
            continue  # a function used as a table; checked below
        name = f"{table.db}.{table.name}".lower().lstrip(".")
        if table.catalog or (name not in allowed_tables and not (not table.db and name in ctes)):
            raise QueryError(f"Table {name} is not available. Use only: {', '.join(sorted(allowed_tables))}.")
    for func in tree.find_all(exp.Anonymous):
        if func.name.lower() not in EXTRA_FUNCTIONS:
            raise QueryError(f"Function {func.name} is not allowed.")
    check_fan_out(tree)
    return query.strip().rstrip(";").strip()
