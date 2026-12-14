"""Persistent storage: SQLite by default, Postgres when DATABASE_URL is set."""
import contextlib
import datetime as dt
import json
import secrets as pysecrets
import sqlite3
from pathlib import Path

from modules import settings

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS events (ts TEXT, date TEXT, module TEXT, case_name TEXT, session_id TEXT, "
    "student_id TEXT, event TEXT, payload TEXT)",
    "CREATE TABLE IF NOT EXISTS policy (case_name TEXT PRIMARY KEY, mode TEXT)",
    "CREATE TABLE IF NOT EXISTS blackout (id TEXT PRIMARY KEY, case_name TEXT, starts TEXT, ends TEXT)",
    "CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT)",
    "CREATE TABLE IF NOT EXISTS grades (cache_key TEXT PRIMARY KEY, result TEXT)",
    "CREATE TABLE IF NOT EXISTS rubric_versions (rubric_id TEXT, version INTEGER, active INTEGER, created TEXT, "
    "note TEXT, data TEXT)",
    "CREATE TABLE IF NOT EXISTS assessments (date TEXT, student_id TEXT, session_id TEXT, rubric_id TEXT, "
    "version INTEGER, kind TEXT, data TEXT)",
    "CREATE TABLE IF NOT EXISTS students (student_id TEXT PRIMARY KEY, data TEXT)",
    "CREATE TABLE IF NOT EXISTS consents (student_id TEXT PRIMARY KEY, date TEXT, active INTEGER)",
    "CREATE TABLE IF NOT EXISTS flags (id TEXT PRIMARY KEY, student_id TEXT, session_id TEXT, skill_id TEXT, "
    "note TEXT, status TEXT, date TEXT)",
    "CREATE TABLE IF NOT EXISTS ai_reports (id TEXT PRIMARY KEY, subject TEXT, kind TEXT, created TEXT, model TEXT, "
    "data_hash TEXT, review TEXT, data TEXT)",
    "CREATE TABLE IF NOT EXISTS plan_done (student_id TEXT, skill_id TEXT, date TEXT)",
    "CREATE TABLE IF NOT EXISTS interventions (id TEXT PRIMARY KEY, source TEXT, data TEXT)",
    "CREATE TABLE IF NOT EXISTS access_log (ts TEXT, role TEXT, action TEXT, student_id TEXT)",
    "CREATE TABLE IF NOT EXISTS placement_config (version INTEGER, created TEXT, note TEXT, data TEXT)",
    "CREATE INDEX IF NOT EXISTS assessments_student ON assessments (student_id, date)",
)
_ready = set()


def _target() -> str:
    return settings.secret("DATABASE_URL") or settings.secret("PREPAI_DB") or str(ROOT / "data" / "prepai.db")


@contextlib.contextmanager
def _connect():
    target = _target()
    postgres = target.startswith(("postgres://", "postgresql://"))
    if postgres:
        import psycopg  # optional dependency
        conn = psycopg.connect(target)
    else:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(target, timeout=10)
    try:
        cur = conn.cursor()

        def run(sql, args=()):
            cur.execute(sql.replace("?", "%s") if postgres else sql, args)
            return cur.fetchall() if cur.description else []

        if target not in _ready:
            for statement in SCHEMA:
                run(statement)
            _ready.add(target)
        yield run
        conn.commit()
    finally:
        conn.close()


def query(sql: str, args=()) -> list:
    with _connect() as run:
        return run(sql, args)


def log(module: str, case_name: str, session_id: str, event: str, student_id: str = "", **payload) -> None:
    now = dt.datetime.now(dt.timezone.utc)
    query("INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
          (now.isoformat(), now.date().isoformat(), module, case_name, session_id, student_id, event,
           json.dumps(payload, ensure_ascii=False)))


def events(event: str = None) -> list:
    sql = "SELECT ts, date, module, case_name, session_id, student_id, event, payload FROM events"
    rows = query(sql + (" WHERE event = ?" if event else "") + " ORDER BY ts", (event,) if event else ())
    keys = ("ts", "date", "module", "case_name", "session_id", "student_id", "event")
    return [dict(zip(keys, r[:7]), **json.loads(r[7])) for r in rows]


def server_key(name: str) -> str:
    """A random key kept in the database, used when no secret is configured."""
    with _connect() as run:
        found = run("SELECT value FROM meta WHERE name = ?", (name,))
        if found:
            return found[0][0]
        value = pysecrets.token_hex(32)
        run("INSERT INTO meta VALUES (?,?)", (name, value))
        return value
