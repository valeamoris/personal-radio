"""Tests for models.py — RadioScript and Song."""
import json
import pytest
from pathlib import Path
from personal_radio.models import Song, RadioScript


class TestSong:
    def test_minimal(self):
        s = Song(title="T", artist="A", intro_script="intro")
        assert s.title == "T"
        assert s.artist == "A"
        assert s.outro_script == ""

    def test_intro_too_long_raises(self):
        with pytest.raises(Exception):
            Song(title="T", artist="A", intro_script="x" * 301)

    def test_outro_defaults_empty(self):
        s = Song(title="T", artist="A", intro_script="i")
        assert s.outro_script == ""


class TestRadioScript:
    def test_from_llm_json_happy(self):
        data = {
            "opening_greeting": "早上好！",
            "songs": [
                {"title": "Yesterday", "artist": "The Beatles",
                 "intro_script": "经典。", "outro_script": "披头士。"},
                {"title": "Hallelujah", "artist": "Leonard Cohen",
                 "intro_script": "名曲。"},
            ],
            "closing_words": "明天见！",
        }
        script = RadioScript.from_llm_json(data)
        assert len(script.songs) == 2
        assert script.opening_greeting == "早上好！"
        assert script.songs[0].outro_script == "披头士。"
        assert script.songs[1].outro_script == ""

    def test_from_llm_json_alt_keys(self):
        data = {
            "greeting": "嗨！",
            "songs": [{"title": "T", "artist": "A", "intro_script": "i"}],
            "closing_words": "再见！",
        }
        script = RadioScript.from_llm_json(data)
        assert script.opening_greeting == "嗨！"

    def test_from_llm_json_tracks_key(self):
        data = {
            "opening_greeting": "H",
            "tracks": [{"title": "T", "artist": "A", "intro_script": "i"}],
            "closing_words": "B",
        }
        script = RadioScript.from_llm_json(data)
        assert len(script.songs) == 1

    def test_from_llm_json_intro_alt(self):
        data = {
            "opening_greeting": "H",
            "songs": [{"title": "T", "artist": "A", "intro": "hello"}],
            "closing_words": "B",
        }
        script = RadioScript.from_llm_json(data)
        assert script.songs[0].intro_script == "hello"

    def test_empty_songs_raises(self):
        with pytest.raises(Exception):
            RadioScript.from_llm_json({
                "opening_greeting": "H", "songs": [], "closing_words": "B",
            })

    def test_too_many_songs_raises(self):
        with pytest.raises(Exception):
            RadioScript.from_llm_json({
                "opening_greeting": "H",
                "songs": [{"title": "T", "artist": "A", "intro_script": "i"}] * 11,
                "closing_words": "B",
            })


class TestShowfile:
    def test_save_and_load_roundtrip(self, tmp_path):
        import personal_radio.models as m
        orig_dir = m.SHOW_DIR
        m.SHOW_DIR = tmp_path
        try:
            script = RadioScript(
                opening_greeting="Greeting",
                songs=[Song(title="T", artist="A", intro_script="intro", outro_script="outro")],
                closing_words="Close",
            )
            path = script.to_showfile()
            assert path.exists()
            loaded = RadioScript.from_showfile()
            assert loaded is not None
            assert loaded.opening_greeting == "Greeting"
            assert loaded.songs[0].title == "T"
        finally:
            m.SHOW_DIR = orig_dir

    def test_from_showfile_no_file(self, tmp_path):
        import personal_radio.models as m
        orig_dir = m.SHOW_DIR
        m.SHOW_DIR = tmp_path
        try:
            assert RadioScript.from_showfile() is None
        finally:
            m.SHOW_DIR = orig_dir

    def test_from_showfile_corrupted(self, tmp_path):
        import personal_radio.models as m
        orig_dir = m.SHOW_DIR
        m.SHOW_DIR = tmp_path
        try:
            p = tmp_path / "latest_show.json"
            p.write_text("not json")
            assert RadioScript.from_showfile() is None
        finally:
            m.SHOW_DIR = orig_dir
