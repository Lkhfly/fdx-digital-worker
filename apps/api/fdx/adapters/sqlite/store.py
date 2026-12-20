from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

from sqlalchemy import URL, create_engine, event, func, select
from sqlalchemy.engine import Connection

from . import schema as s
from fdx.settings import ROOT


def uid() -> str:
    return str(uuid4())


def now(seconds: int = 0) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat(timespec="microseconds")


class Store:
    def __init__(self, data: Path):
        data = data.resolve()
        private_roots = (ROOT.resolve(), Path(gettempdir()).resolve(), Path("/tmp").resolve())
        if not any(data.is_relative_to(allowed) for allowed in private_roots):
            raise ValueError("FDX storage must be inside the project or a private temporary directory")
        data.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = data / "fdx.sqlite3"
        if any(p.is_symlink() for p in (path, data / "fdx.sqlite3-wal", data / "fdx.sqlite3-shm")):
            raise ValueError("FDX database files cannot be symbolic links")
        self.engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"timeout": 5})

        @event.listens_for(self.engine, "connect")
        def configure(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.execute("PRAGMA busy_timeout = 5000")
            cursor.close()

    def read(self):
        return self.engine.connect()

    @contextmanager
    def write(self):
        with self.engine.connect() as cx:
            cx.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                yield cx
                cx.commit()
            except BaseException:
                cx.rollback()
                raise


def add(cx: Connection, table, **data) -> str:
    data.setdefault("id", uid())
    data.setdefault("created_at", now())
    cx.execute(table.insert().values(**data))
    return data["id"]


def row(cx: Connection, table, **keys):
    return cx.execute(select(table).filter_by(**keys)).mappings().first()


def rows(cx: Connection, table, **keys):
    return list(cx.execute(select(table).filter_by(**keys).order_by(table.c.created_at, table.c.id)).mappings())


def scope(record) -> dict:
    return {key: record[key] for key in ("workspace", "case_id", "revision_id")}


def emit(cx: Connection, run, kind: str, **payload) -> int:
    seq = cx.scalar(select(func.max(s.events.c.seq)).where(s.events.c.run_id == run["id"])) or 0
    add(cx, s.events, **scope(run), run_id=run["id"], seq=seq + 1, kind=kind, payload=payload)
    return seq + 1
