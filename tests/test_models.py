"""Tests for RadioScript and Song Pydantic models."""
import pytest
from personal_radio.models import Song, RadioScript


def test_song_minimal():
    s = Song(title="Bohemian Rhapsody", artist="Queen", intro_script="大家好，接下来是一首经典...")
    assert s.title == "Bohemian Rhapsody"
    assert s.artist == "Queen"
    assert s.outro_script == ""


def test_radio_script_from_llm_json_happy():
    data = {
        "opening_greeting": "早上好！今天是个适合听音乐的日子。",
        "songs": [
            {
                "title": "Yesterday",
                "artist": "The Beatles",
                "intro_script": "这是一首跨越时代的经典。",
                "outro_script": "永远的披头士。",
            },
            {
                "title": "Bohemian Rhapsody",
                "artist": "Queen",
                "intro_script": "歌剧摇滚的巅峰之作。",
            },
        ],
        "closing_words": "今天的节目就到这里，明天见！",
    }
    script = RadioScript.from_llm_json(data)
    assert len(script.songs) == 2
    assert script.opening_greeting == data["opening_greeting"]
    assert script.songs[0].outro_script == "永远的披头士。"
    assert script.songs[1].outro_script == ""
    assert script.closing_words == data["closing_words"]


def test_radio_script_from_llm_json_alt_keys():
    """LLM sometimes uses 'greeting' instead of 'opening_greeting'."""
    data = {
        "greeting": "嗨，欢迎收听！",
        "songs": [{"title": "Test", "artist": "Test", "intro_script": "Test intro"}],
        "closing_words": "再见！",
    }
    script = RadioScript.from_llm_json(data)
    assert script.opening_greeting == "嗨，欢迎收听！"


def test_radio_script_from_llm_json_tracks_key():
    """LLM might use 'tracks' instead of 'songs'."""
    data = {
        "opening_greeting": "Hello",
        "tracks": [{"title": "T1", "artist": "A1", "intro_script": "Intro"}],
        "closing_words": "Bye",
    }
    script = RadioScript.from_llm_json(data)
    assert len(script.songs) == 1


def test_radio_script_from_llm_json_intro_alt():
    """LLM might use 'intro' instead of 'intro_script'."""
    data = {
        "opening_greeting": "H",
        "songs": [{"title": "T", "artist": "A", "intro": "Short intro"}],
        "closing_words": "B",
    }
    script = RadioScript.from_llm_json(data)
    assert script.songs[0].intro_script == "Short intro"


def test_radio_script_empty_songs():
    with pytest.raises(Exception):
        RadioScript.from_llm_json({
            "opening_greeting": "H",
            "songs": [],
            "closing_words": "B",
        })


def test_radio_script_intro_too_long():
    with pytest.raises(Exception):
        Song(
            title="T", artist="A",
            intro_script="x" * 301,  # exceeds max_length=300
        )
