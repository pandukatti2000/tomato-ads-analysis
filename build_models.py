"""Create or update the clean views from the .sql files in models/.

    python build_models.py
"""
from pathlib import Path

from db import run

if __name__ == "__main__":
    run("create schema if not exists clean")
    for path in sorted((Path(__file__).parent / "models").glob("*.sql")):
        run(path.read_text(encoding="utf-8"))
        print("built", path.name)
