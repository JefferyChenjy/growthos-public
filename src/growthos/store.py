import re
import sqlite3
import json
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4
from .report.model import Meta, Report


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
    return read_report(directory, key).model_dump(mode="json")


def read_report(directory: Path, key: str) -> Report:
    with database(directory) as db:
        row = db.execute("SELECT data FROM reports WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("unknown report")
        return Report.model_validate_json(row[0])


def listing(directory: Path, host: str | None) -> list:
    with database(directory) as db:
        return [
            dict(report_id=k, meta=json.loads(m))
            for k, m in db.execute(
                "SELECT id,meta FROM reports WHERE ? IS NULL OR host=? ORDER BY rowid DESC",
                (host, host),
            )
        ]


def history(directory: Path) -> list[tuple[str, Meta, int]]:
    """Skip unreadable summaries among the latest 50 saved audits."""
    rows = []
    with database(directory) as db:
        for key, meta, count in db.execute(
            """
            SELECT id, meta,
                CASE WHEN json_valid(data) THEN
                    CASE WHEN json_type(data, '$.findings') = 'array'
                         THEN json_array_length(data, '$.findings') END
                END
            FROM reports ORDER BY rowid DESC LIMIT 50
            """
        ):
            if (
                count is None
                or not isinstance(key, str)
                or not re.fullmatch("[0-9a-f]{32}", key)
            ):
                continue
            try:
                summary = Meta.model_validate_json(meta)
            except ValueError:
                continue
            rows.append((key, summary, count))
    return rows
