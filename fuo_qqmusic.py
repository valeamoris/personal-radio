"""FeelUOwn Provider: QQ Music.

Place at ~/.fuorc/plugins/fuo_qqmusic.py or symlink.
"""
import time
import requests
from feeluown.library import AbstractProvider, ProviderV2
from feeluown.library.models import BriefSongModel
from feeluown.library.excs import MediaNotFound
from feeluown.media import Media, Quality


__alias__ = "QQ 音乐"
__desc__ = "QQ Music search and playback"
__version__ = "0.1.0"

_SEARCH_URL = "https://c.y.qq.com/soso/fcgi-bin/client_search_cp"
_PLAY_URL = "https://u.y.qq.com/cgi-bin/musicu.fcg"
_SOURCE = "qqmusic"


def _qq_search(cookie: str, keyword: str, limit: int = 20) -> list[dict]:
    """Call QQ Music search API. Returns list of {song_id, title, artist}."""
    resp = requests.get(
        _SEARCH_URL,
        params={
            "w": keyword,
            "n": limit,
            "format": "json",
            "p": 1,
            "t": 0,
        },
        headers={"Cookie": cookie, "Referer": "https://y.qq.com"},
        timeout=15,
    )
    data = resp.json()
    songs = []
    for item in data.get("data", {}).get("song", {}).get("list", []):
        songs.append({
            "song_id": item.get("songmid", ""),
            "title": item.get("songname", ""),
            "artist": item.get("singer", [{}])[0].get("name", ""),
        })
    return songs


def _qq_get_play_url(cookie: str, song_id: str) -> str | None:
    """Call QQ Music GetVkey API. Returns streaming URL or None."""
    resp = requests.get(
        _PLAY_URL,
        params={
            "data": (
                '{"req_0":{"module":"vkey.GetVkeyServer","method":"CgiGetVkey",'
                f'"param":{{"guid":"0","songmid":["{song_id}"],"uin":"0"}}}}'
            ),
            "format": "json",
            "_": str(int(time.time() * 1000)),
        },
        headers={"Cookie": cookie, "Referer": "https://y.qq.com"},
        timeout=15,
    )
    data = resp.json()
    try:
        mid_info = data["req_0"]["data"]["midurlinfo"][0]
        purl = mid_info.get("purl", "")
        if not purl:
            return None
        sip_list = data["req_0"]["data"].get("sip", [])
        sip = sip_list[0] if sip_list else ""
        return sip + purl
    except (KeyError, IndexError):
        return None


class QQMusicProvider(AbstractProvider, ProviderV2):
    class meta:
        identifier = _SOURCE
        name = "QQ 音乐"

    def __init__(self):
        super().__init__()
        self._cookie = ""

    @property
    def identifier(self):
        return _SOURCE

    @property
    def name(self):
        return "QQ 音乐"

    def auth(self, user):
        """Store cookie from user credentials."""
        self._cookie = getattr(user, "cookie", "")

    def search(self, keyword, **kwargs):
        results = _qq_search(self._cookie, keyword, limit=20)
        return [
            BriefSongModel(
                identifier=r["song_id"],
                source=_SOURCE,
                title=r["title"],
                artists_name=r["artist"],
            )
            for r in results
        ]

    def song_get_media(self, song, quality=None):
        url = _qq_get_play_url(self._cookie, song.identifier)
        if not url:
            raise MediaNotFound
        return Media(url)

    def song_list_quality(self, song):
        return [Quality.Audio.hq]
