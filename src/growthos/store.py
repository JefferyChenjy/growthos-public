import sqlite3
import json
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4
from .report.model import Report


@contextmanager
def database(directory: Path):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(directory / "growthos.db")) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY,host TEXT,meta TEXT,data TEXT,paths TEXT)"
        )
        yield db


def save(directory: Path, r: Report, paths: list[str] | None = None) -> str:
    key = uuid4().hex
    with database(directory) as db:
        db.execute(
            "INSERT INTO reports VALUES (?,?,?,?,?)",
            (
                key,
                r.meta.start_url.host,
                r.meta.model_dump_json(),
                r.model_dump_json(),
                json.dumps(paths or []),
            ),
        )
    return key


def read(directory: Path, key: str) -> dict:
    with database(directory) as db:
        row = db.execute("SELECT data FROM reports WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("unknown report")
        return Report.model_validate_json(row[0]).model_dump(mode="json")


def listing(directory: Path, host: str | None) -> list:
    with database(directory) as db:
        return [
            dict(report_id=k, meta=json.loads(m))
            for k, m in db.execute(
                "SELECT id,meta FROM reports WHERE ? IS NULL OR host=? ORDER BY rowid DESC",
                (host, host),
            )
        ]
