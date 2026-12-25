"""Copy the mart tables from this computer to the hosted database (NEON_DATABASE_URL in .env).

    python publish.py

Only the mart schema is copied. The raw data stays on this computer.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy.engine import make_url

import db

PG_BIN = os.getenv("PG_BIN", r"C:\Program Files\PostgreSQL\18\bin")


def tool(name):
    return shutil.which(name) or str(Path(PG_BIN) / name)


def settings(url):
    """Connection settings as environment variables, so the password is not on the command line."""
    env = {**os.environ, "PGHOST": url.host, "PGPORT": str(url.port or 5432), "PGUSER": url.username,
           "PGPASSWORD": url.password, "PGDATABASE": url.database}
    if "sslmode" in url.query:
        env["PGSSLMODE"] = url.query["sslmode"]
    return env


def publish():
    target = settings(make_url(os.environ["NEON_DATABASE_URL"]))
    with tempfile.TemporaryDirectory() as folder:
        dump = str(Path(folder) / "mart")
        subprocess.run([tool("pg_dump"), "--format=directory", "--jobs=4", "--schema=mart", "--no-owner",
                        "--no-privileges", "--file", dump], env=settings(db.engine.url), check=True)
        subprocess.run([tool("psql"), "-q", "-c", "drop schema if exists mart cascade"], env=target, check=True)
        subprocess.run([tool("pg_restore"), "--jobs=4", "--no-owner", "--no-privileges", "--exit-on-error",
                        "--dbname", target["PGDATABASE"], dump], env=target, check=True)
        subprocess.run([tool("psql"), "-q", "-c", "vacuum analyze"], env=target, check=True)


if __name__ == "__main__":
    publish()
    print("done")
