"""SQLite (WAL) + tao bang + migration don gian (them cot thieu) + don du lieu cu."""
import sqlite3
import time

from sqlalchemy import event, text
from sqlmodel import Session, SQLModel, create_engine

from .config import settings
from . import models  # noqa: F401  (dang ky bang)

engine = None


def init_engine(path=None):
    """Tao engine SQLite. Goi lai voi path khac (vd test) de doi DB."""
    global engine
    p = path or settings.db_path
    if str(p) != ':memory:':
        from pathlib import Path
        Path(p).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine('sqlite:///%s' % p, connect_args={'check_same_thread': False, 'timeout': 10})

    @event.listens_for(engine, 'connect')
    def _pragmas(dbapi_con, _):
        cur = dbapi_con.cursor()
        cur.execute('PRAGMA journal_mode=WAL')
        cur.execute('PRAGMA synchronous=NORMAL')
        cur.execute('PRAGMA foreign_keys=ON')
        cur.close()

    SQLModel.metadata.create_all(engine)
    migrate()
    return engine


def migrate():
    """Migration don gian: bang da ton tai ma thieu cot moi (model duoc them truong) -> ALTER TABLE ADD COLUMN."""
    with engine.begin() as con:
        for table in SQLModel.metadata.sorted_tables:
            have = {r[1] for r in con.execute(text('PRAGMA table_info("%s")' % table.name))}
            for col in table.columns:
                if col.name not in have:
                    typ = col.type.compile(dialect=engine.dialect)
                    con.execute(text('ALTER TABLE "%s" ADD COLUMN %s %s' % (table.name, col.name, typ)))


def session():
    return Session(engine)


def cleanup(retention_days=None):
    """Xoa telemetry cu hon retention_days (mac dinh settings.telemetry_retention_days). Tra ve so dong xoa."""
    days = retention_days if retention_days is not None else settings.telemetry_retention_days
    cut = time.time() - days * 86400
    with engine.begin() as con:
        r = con.execute(text('DELETE FROM telemetry WHERE ts < :c'), {'c': cut})
        return r.rowcount


def raw_rows(sql, params=None):
    """Truy van doc nhanh (thong ke / CSV) tra ve list dict."""
    with engine.connect() as con:
        res = con.execute(text(sql), params or {})
        cols = list(res.keys())
        return [dict(zip(cols, row)) for row in res.fetchall()]


__all__ = ['init_engine', 'session', 'cleanup', 'raw_rows', 'sqlite3']
