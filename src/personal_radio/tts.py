"""豆包 TTS wrapper — short-text REST API."""
import base64
import hashlib
import time
from pathlib import Path

import requests
import structlog

logger = structlog.get_logger()

TEMP_DIR = Path("data/tts_cache")


class TTSError(Exception):
    pass


def _ensure_temp_dir() -> Path:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    return TEMP_DIR


def synthesize(
    text: str,
    app_id: str,
    access_token: str,
    voice_type: str = "BV701_streaming",
    base_url: str = "https://openspeech.bytedance.com/api/v1/tts",
) -> bytes:
    """Synthesize speech from text. Returns raw audio bytes (mp3)."""
    if not text.strip():
        raise ValueError("TTS text must not be empty")

    resp = requests.post(
        base_url,
        headers={
            "Authorization": f"Bearer;{access_token}",
            "Content-Type": "application/json",
        },
        json={
            "app": {"appid": app_id, "token": "personal_radio", "cluster": "volcano_tts"},
            "user": {"uid": "personal-radio"},
            "audio": {
                "voice_type": voice_type,
                "encoding": "mp3",
                "speed_ratio": 1.0,
                "loudness_ratio": 1.0,
            },
            "request": {
                "reqid": f"radio-{int(time.time() * 1000)}",
                "text": text,
                "text_type": "plain",
                "operation": "query",
            },
        },
        timeout=30,
    )
    if not resp.ok:
        raise TTSError(f"TTS API error: HTTP {resp.status_code}: {resp.text[:200]}")

    data = resp.json()
    if data.get("code") != 3000:
        raise TTSError(f"TTS API error: code={data.get('code')}, message={data.get('message', 'unknown')}")

    audio_b64 = data.get("data")
    if not audio_b64:
        raise TTSError("TTS response missing audio data")

    return base64.b64decode(audio_b64)


def synthesize_to_file(
    text: str,
    app_id: str,
    access_token: str,
    voice_type: str = "BV701_streaming",
    base_url: str = "https://openspeech.bytedance.com/api/v1/tts",
) -> Path:
    """Synthesize speech and save to a temp file. Returns file path."""
    tmp_dir = _ensure_temp_dir()
    stable_hash = hashlib.md5(text.encode()).hexdigest()[:8]
    filename = f"tts_{stable_hash}.mp3"
    filepath = tmp_dir / filename

    # Cache hit — same text already synthesized
    if filepath.exists():
        logger.debug("TTS cache hit", chars=len(text), path=str(filepath))
        return filepath

    audio_bytes = synthesize(text, app_id, access_token, voice_type, base_url)
    with open(filepath, "wb") as f:
        f.write(audio_bytes)

    logger.debug("TTS synthesized", chars=len(text), path=str(filepath))
    return filepath
