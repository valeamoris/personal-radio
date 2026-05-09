"""豆包 TTS wrapper — V1 REST + V3 upgrade with emotion control."""
import base64
import hashlib
import time
from pathlib import Path

import requests
import structlog

logger = structlog.get_logger()

FEELUOWN_HOME = Path.home() / ".FeelUOwn"
TEMP_DIR = FEELUOWN_HOME / "data" / "personal_radio" / "tts_cache"
V3_DEFAULT_URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"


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
    resource_id: str = "",
    options: "TTSOptions | None" = None,
) -> bytes:
    """Synthesize speech from text. Returns raw audio bytes (mp3).

    When resource_id is set (e.g. "seed-tts-2.0"), uses V3 API with
    X-Api-Key auth. Otherwise uses V1 API with Bearer token auth.
    """
    if not text.strip():
        raise ValueError("TTS text must not be empty")

    if resource_id:
        return _synthesize_v3(
            text, access_token, resource_id, voice_type, options
        )
    return _synthesize_v1(
        text, app_id, access_token, voice_type, base_url, options
    )


def _synthesize_v1(
    text: str,
    app_id: str,
    access_token: str,
    voice_type: str,
    base_url: str,
    options: "TTSOptions | None",
) -> bytes:
    body: dict = {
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
    }
    if options and options.emotion:
        body["audio"]["emotion"] = options.emotion

    resp = requests.post(
        base_url,
        headers={
            "Authorization": f"Bearer;{access_token}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=30,
    )
    return _parse_response(resp)


def _synthesize_v3(
    text: str,
    api_key: str,
    resource_id: str,
    speaker: str,
    options: "TTSOptions | None",
) -> bytes:
    audio_params: dict = {"format": "mp3", "sample_rate": 24000}
    if options and options.emotion:
        audio_params["emotion"] = options.emotion
    if options and options.emotion_scale:
        audio_params["emotion_scale"] = options.emotion_scale

    additions: dict = {}
    if options and options.context_texts:
        additions["context_texts"] = options.context_texts

    body = {
        "user": {"uid": "personal-radio"},
        "req_params": {
            "text": text,
            "speaker": speaker,
            "audio_params": audio_params,
        },
    }
    if additions:
        import json
        body["req_params"]["additions"] = json.dumps(additions)

    resp = requests.post(
        V3_DEFAULT_URL,
        headers={
            "X-Api-Key": api_key,
            "X-Api-Resource-Id": resource_id,
            "Content-Type": "application/json",
        },
        json=body,
        timeout=30,
    )
    return _parse_v3_stream(resp)


def _parse_response(resp) -> bytes:
    if not resp.ok:
        raise TTSError(f"TTS API error: HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    if data.get("code") != 3000:
        raise TTSError(f"TTS API error: code={data.get('code')}, message={data.get('message', 'unknown')}")
    audio_b64 = data.get("data")
    if not audio_b64:
        raise TTSError("TTS response missing audio data")
    return base64.b64decode(audio_b64)


def _parse_v3_stream(resp) -> bytes:
    """Parse V3 streaming NDJSON response — concatenate audio chunks."""
    if not resp.ok:
        raise TTSError(f"TTS API error: HTTP {resp.status_code}: {resp.text[:200]}")
    chunks = []
    for line in resp.iter_lines():
        if not line:
            continue
        if isinstance(line, bytes):
            line = line.decode()
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        try:
            obj = __import__("json").loads(line)
        except Exception:
            continue
        code = obj.get("code", 0)
        # V3 codes: 0=audio chunk, 20000000=final OK
        if code == 20000000:
            break
        if code != 0:
            msg = obj.get("message", "unknown")
            raise TTSError(f"TTS API error: code={code}, message={msg}")
        audio_b64 = obj.get("data")
        if audio_b64:
            chunks.append(base64.b64decode(audio_b64))
    if not chunks:
        raise TTSError("TTS streaming response contained no audio data")
    return b"".join(chunks)


def synthesize_to_file(
    text: str,
    app_id: str,
    access_token: str,
    voice_type: str = "BV701_streaming",
    base_url: str = "https://openspeech.bytedance.com/api/v1/tts",
    resource_id: str = "",
    options: "TTSOptions | None" = None,
) -> Path:
    """Synthesize speech and save to a temp file. Returns file path."""
    tmp_dir = _ensure_temp_dir()
    # Include emotion in hash so different emotions get different cache files
    hash_input = text
    if options:
        hash_input += f"|{options.emotion}|{options.emotion_scale}"
    stable_hash = hashlib.md5(hash_input.encode()).hexdigest()[:8]
    filename = f"tts_{stable_hash}.mp3"
    filepath = tmp_dir / filename

    if filepath.exists():
        logger.debug("TTS cache hit", chars=len(text), path=str(filepath))
        return filepath

    audio_bytes = synthesize(
        text, app_id, access_token, voice_type, base_url,
        resource_id=resource_id, options=options,
    )
    with open(filepath, "wb") as f:
        f.write(audio_bytes)

    logger.debug("TTS synthesized", chars=len(text), path=str(filepath))
    return filepath
