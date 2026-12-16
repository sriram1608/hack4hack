import sqlite3
from pathlib import Path
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "proof_or_silence_v2.db"
UPLOAD_DIR = BASE_DIR / "uploads"
CLIPS_DIR = BASE_DIR / "clips"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
CLIPS_DIR.mkdir(parents=True, exist_ok=True)


def init_db() -> None:
    """Initialize SQLite schema for V2 meetings, utterances, items (with multi-mentions), and grounded Q&A."""
    with get_conn() as conn:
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


@contextmanager
def get_conn():
    """Yield a SQLite connection configured with Row access and automatic commit."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
