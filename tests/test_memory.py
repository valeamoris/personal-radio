"""Tests for memory.py — SQLite layer."""
import pytest
from personal_radio.memory import (
    get_conn,
    init_db,
    load_profile,
    get_recent_listens,
    get_last_diary_entry,
    log_listen,
    save_diary_entry,
)


@pytest.fixture
def db():
    """In-memory SQLite for testing."""
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS taste_profile (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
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
    """)
    conn.commit()
    yield conn
    conn.close()


def test_load_profile_cold_start(db):
    profile = load_profile(db)
    assert profile == {}


def test_get_recent_listens_empty(db):
    listens = get_recent_listens(db)
    assert listens == []


def test_log_and_retrieve_listen(db):
    log_listen(db, "Test Song", "Test Artist", "id123", "played", "session1")
    listens = get_recent_listens(db)
    assert len(listens) == 1
    assert listens[0]["song_title"] == "Test Song"
    assert listens[0]["action"] == "played"


def test_log_listen_limit_respected(db):
    for i in range(60):
        log_listen(db, f"Song{i}", f"Artist{i}", f"id{i}", "played", f"s{i}")
    listens = get_recent_listens(db, limit=50)
    assert len(listens) == 50


def test_diary_save_and_retrieve(db):
    save_diary_entry(db, "今天是个好日子", "session1")
    entry = get_last_diary_entry(db)
    assert entry == "今天是个好日子"


def test_diary_empty(db):
    assert get_last_diary_entry(db) is None
