"""QQ Music API wrapper — mobile search + GetVkey streaming URLs."""
import json
from dataclasses import dataclass

import requests
import structlog

logger = structlog.get_logger()

SEARCH_URL = "https://c.y.qq.com/soso/fcgi-bin/client_search_cp"
VKEY_URL = "https://u.y.qq.com/cgi-bin/musicu.fcg"
GUID = "85880580"


class QQMusicError(Exception):
    pass


class AuthError(QQMusicError):
    pass


@dataclass
class SearchResult:
    song_id: str
    title: str
    artist: str
    album: str


_HEADERS_BASE = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://y.qq.com",
    "Origin": "https://y.qq.com",
}


def _get(cookie: str, url: str, params: dict) -> requests.Response:
    """GET with auth headers and unified error handling."""
    headers = {**_HEADERS_BASE, "Cookie": cookie}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=15)
    except requests.Timeout:
        raise QQMusicError("QQ Music API timeout")
    if resp.status_code in (401, 403):
        raise AuthError(
            "QQ Music Cookie 已过期。请运行 radio cookie-refresh 更新 Cookie。\n"
            "步骤: 1) 在浏览器中打开 y.qq.com 并登录\n"
            "      2) 打开开发者工具 → Application → Cookies\n"
            "      3) 复制所有 Cookie 字符串\n"
            "      4) 粘贴到 config/config.yaml 的 qqmusic.cookie 字段"
        )
    if not resp.ok:
        raise QQMusicError(f"QQ Music API error: HTTP {resp.status_code}")
    return resp


def search(cookie: str, title: str, artist: str = "", limit: int = 3) -> list[SearchResult]:
    """Search QQ Music for a song. Returns best matches."""
    query = f"{title} {artist}".strip()
    resp = _get(cookie, SEARCH_URL, {
        "format": "json", "w": query, "n": limit, "p": 1,
        "cr": 1, "new_json": 1, "catZhida": 0,
    })
    data = resp.json()
    if data.get("code") != 0:
        raise QQMusicError(f"QQ Music search error: code={data.get('code')}")

    songs = data.get("data", {}).get("song", {}).get("list", [])
    results = []
    for s in songs:
        singers = s.get("singer", [])
        artist_str = " / ".join(si.get("name", "") for si in singers)
        results.append(SearchResult(
            song_id=str(s.get("mid", s.get("songmid", ""))),
            title=s.get("name", s.get("songname", title)),
            artist=artist_str,
            album=s.get("album", {}).get("name", s.get("albumname", "")),
        ))
    return results


def get_play_url(cookie: str, song_id: str) -> str | None:
    """Get a streaming play URL via the GetVkey API."""
    resp = _get(cookie, VKEY_URL, {
        "format": "json",
        "data": json.dumps({
            "req_0": {
                "module": "vkey.GetVkeyServer",
                "method": "CgiGetVkey",
                "param": {
                    "guid": GUID,
                    "songmid": [song_id],
                    "songtype": [0],
                    "uin": "0",
                    "loginflag": 1,
                    "platform": "20",
                },
            }
        }),
    })
    data = resp.json()
    info = data.get("req_0", {}).get("data", {}).get("midurlinfo", [{}])
    if not info:
        return None
    purl = info[0].get("purl", "")
    sip = data.get("req_0", {}).get("data", {}).get("sip", [])
    if purl and sip:
        return sip[0] + purl
    return None
