"""Tests for qqmusic.py."""
import pytest
from personal_radio.qqmusic import search, get_play_url, SearchResult


def test_search_result_dataclass():
    r = SearchResult(song_id="1", title="T", artist="A", album="AL")
    assert r.song_id == "1"
    assert r.title == "T"
    assert r.artist == "A"
    assert r.album == "AL"
