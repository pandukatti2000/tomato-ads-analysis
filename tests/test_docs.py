"""The documents must agree with the database."""
import re
from pathlib import Path

import pytest

from app.database import run_query, table_columns

DOCS = Path(__file__).parent.parent / "docs"
EXPECTED = {
    1: [440228493], 2: [411], 3: [2.29], 4: [5.25], 5: [7774394.02], 6: [3.12], 7: ["Ahmedabad", 3.33],
    8: ["Pizza", 5.97], 9: [True, 573.55], 10: [21, -396176, -20.91], 11: [3.95, 1.59],
    12: ["Che Street Food Kitchen 93", 40783.67], 13: [18.83], 14: [114736, 0.67], 15: [43177],
}


def queries():
    text = (DOCS / "answers.md").read_text(encoding="utf-8")
    return {int(number): query for number, query in re.findall(r"## Q(\d+)\..*?```sql\n(.*?);\n```", text, re.S)}


@pytest.mark.parametrize("number", EXPECTED)
def test_answer(number):
    columns, rows = run_query(queries()[number])
    assert [rows[0][c] for c in columns][:len(EXPECTED[number])] == EXPECTED[number]


def test_every_column_is_in_the_data_dictionary():
    text = (DOCS / "data_dictionary.md").read_text(encoding="utf-8")
    documented = {
        name: re.findall(r"^\| `(\w+)` \|", body, re.M)
        for name, body in re.findall(r"^### (mart\.\w+)\n(.*?)(?=^##|\Z)", text, re.S | re.M)
    }
    assert documented == {name: [c.split(" ")[0] for c in columns] for name, columns in table_columns().items()}
