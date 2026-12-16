import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
_IS_SERVERLESS = bool(os.getenv("VERCEL"))
_RUNTIME_DIR = Path("/tmp/proof_or_silence_v2") if _IS_SERVERLESS else BASE_DIR
_RUNTIME_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = _RUNTIME_DIR / "proof_or_silence_v2.db"
UPLOAD_DIR = _RUNTIME_DIR / "uploads"
CLIPS_DIR = _RUNTIME_DIR / "clips"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
CLIPS_DIR.mkdir(parents=True, exist_ok=True)

_pg_initialized = False
_sqlite_initialized = False


def get_postgres_url() -> str:
    return (
        os.getenv("DATABASE_URL_POOLED")
        or os.getenv("POSTGRES_URL")
        or os.getenv("DATABASE_URL")
        or ""
    ).strip()


def is_postgres() -> bool:
    return bool(get_postgres_url())


class _PgCursorWrapper:
    def __init__(self, cur, lastrowid=None):
        self._cur = cur
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _PgConnWrapper:
    def __init__(self, raw_conn):
        self._conn = raw_conn

    def execute(self, sql: str, params=()):
        pg_sql = sql.replace("?", "%s")
        stripped = pg_sql.lstrip()
        upper = stripped.upper()
        is_insert = upper.startswith("INSERT INTO ") and "RETURNING" not in upper
        if is_insert:
            pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id"
        cur = self._conn.cursor()
        cur.execute(pg_sql, params or ())
        last_id = None
        if is_insert:
            row = cur.fetchone()
            if row is not None:
                last_id = row["id"] if isinstance(row, dict) else row[0]
        return _PgCursorWrapper(cur, lastrowid=last_id)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def _init_postgres(pg_url: str) -> None:
    import psycopg
    from psycopg.rows import dict_row

    stmts = [
        """
        CREATE TABLE IF NOT EXISTS meetings (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            meeting_date TEXT NOT NULL,
            audio_filename TEXT NOT NULL,
            audio_path TEXT NOT NULL,
            duration_sec DOUBLE PRECISION DEFAULT 0,
            status TEXT DEFAULT 'ready',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS utterances (
            id SERIAL PRIMARY KEY,
            meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            seq INTEGER NOT NULL,
            utterance_key TEXT NOT NULL,
            speaker_id INTEGER NOT NULL,
            speaker_name TEXT NOT NULL,
            start_sec DOUBLE PRECISION NOT NULL,
            end_sec DOUBLE PRECISION NOT NULL,
            text TEXT NOT NULL,
            confidence DOUBLE PRECISION DEFAULT 0.9
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_utterances_meeting_seq ON utterances(meeting_id, seq)",
        """
        CREATE TABLE IF NOT EXISTS extracted_items (
            id SERIAL PRIMARY KEY,
            meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            item_type TEXT NOT NULL,
            summary TEXT NOT NULL,
            owner TEXT DEFAULT '',
            raw_deadline TEXT DEFAULT '',
            resolved_date TEXT DEFAULT '',
            utterance_id INTEGER,
            utterance_key TEXT DEFAULT '',
            start_sec DOUBLE PRECISION DEFAULT 0,
            end_sec DOUBLE PRECISION DEFAULT 0,
            exact_quote TEXT DEFAULT '',
            mentions_json TEXT DEFAULT '[]',
            asr_confidence DOUBLE PRECISION DEFAULT 0.0,
            match_score DOUBLE PRECISION DEFAULT 0.0,
            confidence_score INTEGER DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'verified',
            superseded_by_id INTEGER,
            supersedes_ids_json TEXT DEFAULT '[]',
            reversal_reason TEXT DEFAULT '',
            block_reason TEXT DEFAULT ''
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_items_meeting ON extracted_items(meeting_id, item_type, status)",
        """
        CREATE TABLE IF NOT EXISTS cross_meeting_flags (
            id SERIAL PRIMARY KEY,
            meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            previous_meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            topic TEXT NOT NULL,
            summary TEXT NOT NULL,
            meeting1_evidence_json TEXT NOT NULL,
            meeting2_evidence_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS qa_history (
            id SERIAL PRIMARY KEY,
            meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            grounded INTEGER NOT NULL DEFAULT 0,
            citations_json TEXT NOT NULL DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
    ]
    with psycopg.connect(pg_url, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            for stmt in stmts:
                cur.execute(stmt)
        conn.commit()


def init_db() -> None:
    """Initialize SQLite or Postgres schema lazily and safely."""
    global _pg_initialized, _sqlite_initialized
    pg_url = get_postgres_url()
    if pg_url:
        _init_postgres(pg_url)
        _pg_initialized = True
        return

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS meetings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                meeting_date TEXT NOT NULL,
                audio_filename TEXT NOT NULL,
                audio_path TEXT NOT NULL,
                duration_sec REAL DEFAULT 0,
                status TEXT DEFAULT 'ready',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS utterances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                seq INTEGER NOT NULL,
                utterance_key TEXT NOT NULL,
                speaker_id INTEGER NOT NULL,
                speaker_name TEXT NOT NULL,
                start_sec REAL NOT NULL,
                end_sec REAL NOT NULL,
                text TEXT NOT NULL,
                confidence REAL DEFAULT 0.9,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_utterances_meeting_seq
                ON utterances(meeting_id, seq);

            CREATE TABLE IF NOT EXISTS extracted_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                item_type TEXT NOT NULL,
                summary TEXT NOT NULL,
                owner TEXT DEFAULT '',
                raw_deadline TEXT DEFAULT '',
                resolved_date TEXT DEFAULT '',
                utterance_id INTEGER,
                utterance_key TEXT DEFAULT '',
                start_sec REAL DEFAULT 0,
                end_sec REAL DEFAULT 0,
                exact_quote TEXT DEFAULT '',
                mentions_json TEXT DEFAULT '[]',
                asr_confidence REAL DEFAULT 0.0,
                match_score REAL DEFAULT 0.0,
                confidence_score INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'verified',
                superseded_by_id INTEGER,
                supersedes_ids_json TEXT DEFAULT '[]',
                reversal_reason TEXT DEFAULT '',
                block_reason TEXT DEFAULT '',
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_items_meeting
                ON extracted_items(meeting_id, item_type, status);

            CREATE TABLE IF NOT EXISTS cross_meeting_flags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                previous_meeting_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                summary TEXT NOT NULL,
                meeting1_evidence_json TEXT NOT NULL,
                meeting2_evidence_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY (previous_meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS qa_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                grounded INTEGER NOT NULL DEFAULT 0,
                citations_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
        _sqlite_initialized = True
    finally:
        conn.close()


@contextmanager
def get_conn():
    """Yield a database connection (Postgres on Vercel, SQLite locally) with Row-like dict access."""
    global _pg_initialized, _sqlite_initialized
    pg_url = get_postgres_url()
    if pg_url:
        import psycopg
        from psycopg.rows import dict_row

        if not _pg_initialized:
            _init_postgres(pg_url)
            _pg_initialized = True
        raw_conn = psycopg.connect(pg_url, row_factory=dict_row)
        conn = _PgConnWrapper(raw_conn)
        try:
            yield conn
            conn.commit()
        except Exception:
            raw_conn.rollback()
            raise
        finally:
            conn.close()
        return

    if not _sqlite_initialized:
        init_db()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
