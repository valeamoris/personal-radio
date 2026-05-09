"""SQLite memory layer — listen history, taste profile, diary."""
import sqlite3
from pathlib import Path

import structlog

logger = structlog.get_logger()

FEELUOWN_HOME = Path.home() / ".FeelUOwn"
DB_DIR = FEELUOWN_HOME / "data" / "personal_radio"
DB_PATH = DB_DIR / "radio.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS taste_profile (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL  -- JSON
);

CREATE TABLE IF NOT EXISTS listen_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    song_title TEXT NOT NULL,
    artist TEXT NOT NULL,
    qqmusic_id TEXT DEFAULT '',
    action TEXT NOT NULL CHECK(action IN ('played', 'skipped', 'liked')),
    session_id TEXT NOT NULL,
    played_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS diary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry TEXT NOT NULL,
    session_id TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_history_session ON listen_history(session_id);
CREATE INDEX IF NOT EXISTS idx_history_played_at ON listen_history(played_at);
"""


def get_conn() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
        logger.info("database initialized", path=str(DB_PATH))
    except sqlite3.DatabaseError as e:
        logger.error("database init failed", error=str(e))
        raise
    finally:
        conn.close()


def load_profile(conn: sqlite3.Connection) -> dict:
    """Load taste profile as a dict. Returns empty dict on cold start."""
    try:
        rows = conn.execute("SELECT key, value FROM taste_profile").fetchall()
        return {r["key"]: r["value"] for r in rows}
    except sqlite3.DatabaseError as e:
        logger.warning("failed to load taste profile, using empty", error=str(e))
        return {}


def get_recent_listens(
    conn: sqlite3.Connection, limit: int = 50
) -> list[dict]:
    rows = conn.execute(
        "SELECT song_title, artist, action, played_at "
        "FROM listen_history ORDER BY played_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_last_diary_entry(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT entry FROM diary ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    return row["entry"] if row else None


def log_listen(
    conn: sqlite3.Connection, song_title: str, artist: str,
    qqmusic_id: str, action: str, session_id: str,
) -> None:
    conn.execute(
        "INSERT INTO listen_history (song_title, artist, qqmusic_id, action, session_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (song_title, artist, qqmusic_id, action, session_id),
    )
    conn.commit()
    logger.debug("listen logged", song=song_title, action=action)


def save_diary_entry(conn: sqlite3.Connection, entry: str, session_id: str) -> None:
    conn.execute(
        "INSERT INTO diary (entry, session_id) VALUES (?, ?)",
        (entry, session_id),
    )
    conn.commit()
