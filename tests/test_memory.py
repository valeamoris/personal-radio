"""Tests for memory.py — SQLite layer."""
import sqlite3
import pytest
from personal_radio.memory import (
    init_db, get_conn, load_profile, get_recent_listens,
    get_last_diary_entry, log_listen, save_diary_entry,
)


class TestInMemory:
    @pytest.fixture
    def db(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS taste_profile (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS listen_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                song_title TEXT NOT NULL, artist TEXT NOT NULL,
                qqmusic_id TEXT DEFAULT '', action TEXT NOT NULL
                CHECK(action IN ('played','skipped','liked')),
                session_id TEXT NOT NULL,
                played_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS diary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry TEXT NOT NULL, session_id TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        yield conn
        conn.close()

    def test_load_profile_empty(self, db):
        assert load_profile(db) == {}

    def test_load_profile_with_data(self, db):
        db.execute("INSERT INTO taste_profile VALUES ('favorite_artists', '周杰伦')")
        db.commit()
        p = load_profile(db)
        assert p["favorite_artists"] == "周杰伦"

    def test_recent_listens_empty(self, db):
        assert get_recent_listens(db) == []

    def test_log_and_retrieve(self, db):
        log_listen(db, "Song1", "Artist1", "id1", "played", "s1")
        listens = get_recent_listens(db)
        assert len(listens) == 1
        assert listens[0]["song_title"] == "Song1"
        assert listens[0]["action"] == "played"

    def test_log_limit(self, db):
        for i in range(60):
            log_listen(db, f"S{i}", f"A{i}", f"id{i}", "played", f"s{i}")
        assert len(get_recent_listens(db, limit=50)) == 50

    def test_log_all_actions(self, db):
        for action in ("played", "skipped", "liked"):
            log_listen(db, "S", "A", "id", action, "s")
        assert len(get_recent_listens(db)) == 3

    def test_listens_ordered_by_time(self, db):
        import time
        log_listen(db, "Old", "A", "1", "played", "s1")
        time.sleep(1.1)
        log_listen(db, "New", "A", "2", "played", "s2")
        listens = get_recent_listens(db)
        assert listens[0]["song_title"] == "New"

    def test_diary_save_and_retrieve(self, db):
        save_diary_entry(db, "今天天气不错", "s1")
        assert get_last_diary_entry(db) == "今天天气不错"

    def test_diary_retrieves_latest(self, db):
        import time
        save_diary_entry(db, "第一天", "s1")
        time.sleep(1.1)
        save_diary_entry(db, "第二天", "s2")
        assert get_last_diary_entry(db) == "第二天"

    def test_diary_empty(self, db):
        assert get_last_diary_entry(db) is None
