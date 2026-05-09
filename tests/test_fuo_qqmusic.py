"""Tests for QQ Music FeelUOwn provider."""
import sys
import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _mock_feeluown_imports():
    """Mock feeluown imports so tests run without FeelUOwn runtime."""
    mock_feeluown = MagicMock()
    mock_feeluown.library = MagicMock()
    mock_feeluown.library.models = MagicMock()
    mock_feeluown.library.excs = MagicMock()
    mock_feeluown.media = MagicMock()

    mock_feeluown.library.AbstractProvider = type("AbstractProvider", (), {})
    mock_feeluown.library.ProviderV2 = type("ProviderV2", (), {})
    class _BriefSongModel:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    class _Media:
        def __init__(self, url):
            self.url = url

    mock_feeluown.library.models.BriefSongModel = _BriefSongModel
    mock_feeluown.library.excs.MediaNotFound = type("MediaNotFound", (Exception,), {})
    mock_feeluown.media.Media = _Media
    mock_feeluown.media.Quality = MagicMock()
    mock_feeluown.media.Quality.Audio.hq = "hq"

    sys.modules["feeluown"] = mock_feeluown
    sys.modules["feeluown.library"] = mock_feeluown.library
    sys.modules["feeluown.library.models"] = mock_feeluown.library.models
    sys.modules["feeluown.library.excs"] = mock_feeluown.library.excs
    sys.modules["feeluown.media"] = mock_feeluown.media

    yield

    for mod in list(sys.modules):
        if mod.startswith("feeluown") or mod == "fuo_qqmusic":
            del sys.modules[mod]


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


class TestQQMusicApiParsers:
    @patch("fuo_qqmusic.requests.get")
    def test_qq_search_parses_song_list(self, mock_get):
        from fuo_qqmusic import _qq_search

        response = MagicMock()
        response.json.return_value = {
            "data": {
                "song": {
                    "list": [
                        {
                            "songmid": "m1",
                            "songname": "Song A",
                            "singer": [{"name": "Artist A"}],
                        },
                    ]
                }
            }
        }
        mock_get.return_value = response

        rows = _qq_search("cookie=1", "Song A", limit=1)
        assert rows == [{"song_id": "m1", "title": "Song A", "artist": "Artist A"}]

    @patch("fuo_qqmusic.requests.get")
    def test_qq_get_play_url_returns_full_url(self, mock_get):
        from fuo_qqmusic import _qq_get_play_url

        response = MagicMock()
        response.json.return_value = {
            "req_0": {
                "data": {
                    "midurlinfo": [{"purl": "path/file.m4a"}],
                    "sip": ["https://stream.qq.com/"],
                }
            }
        }
        mock_get.return_value = response

        url = _qq_get_play_url("cookie=1", "m1")
        assert url == "https://stream.qq.com/path/file.m4a"

    @patch("fuo_qqmusic.requests.get")
    def test_qq_get_play_url_returns_none_when_purl_empty(self, mock_get):
        from fuo_qqmusic import _qq_get_play_url

        response = MagicMock()
        response.json.return_value = {
            "req_0": {"data": {"midurlinfo": [{"purl": ""}], "sip": ["https://x/"]}}
        }
        mock_get.return_value = response

        assert _qq_get_play_url("cookie=1", "m1") is None

    @patch("fuo_qqmusic.requests.get")
    def test_qq_get_play_url_handles_missing_fields(self, mock_get):
        from fuo_qqmusic import _qq_get_play_url

        response = MagicMock()
        response.json.return_value = {"req_0": {"data": {}}}
        mock_get.return_value = response

        assert _qq_get_play_url("cookie=1", "m1") is None
