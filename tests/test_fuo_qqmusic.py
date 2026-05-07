"""Tests for QQ Music FeelUOwn provider."""
import pytest
from unittest.mock import patch, MagicMock


class TestQQMusicProvider:
    @pytest.fixture
    def provider(self):
        from fuo_qqmusic import QQMusicProvider
        p = QQMusicProvider()
        p._cookie = "test_cookie"
        return p

    def test_identifier(self, provider):
        assert provider.identifier == "qqmusic"

    def test_name(self, provider):
        assert provider.name == "QQ 音乐"

    @patch("fuo_qqmusic._qq_search")
    def test_search_returns_brief_songs(self, mock_search, provider):
        from feeluown.library.models import BriefSongModel
        mock_search.return_value = [
            {"song_id": "abc123", "title": "Yesterday", "artist": "Beatles"},
            {"song_id": "def456", "title": "Hotel California", "artist": "Eagles"},
        ]
        results = provider.search("Yesterday")
        assert len(results) == 2
        assert results[0].identifier == "abc123"
        assert results[0].title == "Yesterday"
        assert results[0].artists_name == "Beatles"
        assert results[0].source == "qqmusic"

    @patch("fuo_qqmusic._qq_search")
    def test_search_empty(self, mock_search, provider):
        mock_search.return_value = []
        results = provider.search("NonExistentSong12345")
        assert results == []

    @patch("fuo_qqmusic._qq_get_play_url")
    def test_song_get_media_returns_url(self, mock_get_url, provider):
        from feeluown.media import Media
        mock_get_url.return_value = "http://stream.qq.com/abc.m4a"
        song = MagicMock()
        song.identifier = "abc123"
        media = provider.song_get_media(song)
        assert isinstance(media, Media)
        assert "http://stream.qq.com" in media.url

    @patch("fuo_qqmusic._qq_get_play_url")
    def test_song_get_media_no_url(self, mock_get_url, provider):
        from feeluown.library.excs import MediaNotFound
        mock_get_url.return_value = None
        song = MagicMock()
        song.identifier = "bad_id"
        with pytest.raises(MediaNotFound):
            provider.song_get_media(song)

    def test_song_list_quality(self, provider):
        qualities = provider.song_list_quality(MagicMock())
        from feeluown.media import Quality
        assert Quality.Audio.hq in qualities
