"""FFmpeg pre-mix — TTS voice over quiet song intro, then full song.

Since FeelUOwn uses a single mpv instance, we pre-bake the bed music
effect offline: TTS audio mixed with the first N seconds of the song
at low volume. The resulting file is loaded into the playlist before
the full song.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path


class FFmpegNotFound(RuntimeError):
    """ffmpeg is not installed."""


class MixerError(RuntimeError):
    """FFmpeg pre-mix failed."""


def _check_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise FFmpegNotFound(
            "ffmpeg not found. Install with: brew install ffmpeg"
        )
    return path


def pre_mix_tts_and_song(
    tts_path: Path,
    song_url: str,
    intro_duration: int = 30,
    bed_volume: float = 0.1,
) -> Path:
    """Mix TTS audio with song intro at low volume.

    1. Download first `intro_duration` seconds of song
    2. Reduce volume to `bed_volume` (0.0-1.0)
    3. Mix TTS + low-volume song intro with amix
    Returns path to mixed mp3 file.
    """
    _check_ffmpeg()

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_song:
        song_intro = Path(tmp_song.name)

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_low:
        song_low = Path(tmp_low.name)

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_out:
        output = Path(tmp_out.name)

    try:
        # Step 1: Download song intro
        _run_ffmpeg([
            "-y",
            "-i", song_url,
            "-ss", "0",
            "-t", str(intro_duration),
            "-c", "copy",
            str(song_intro),
        ], "download song intro")

        # Step 2: Lower volume
        _run_ffmpeg([
            "-y",
            "-i", str(song_intro),
            "-af", f"volume={bed_volume}",
            str(song_low),
        ], "lower volume")

        # Step 3: Mix TTS (primary) + low song (secondary), length = TTS length
        _run_ffmpeg([
            "-y",
            "-i", str(tts_path),
            "-i", str(song_low),
            "-filter_complex",
            "[0:a][1:a]amix=inputs=2:duration=first",
            str(output),
        ], "mix TTS + low song")

        return output

    finally:
        # Clean up intermediate files
        for tmp in (song_intro, song_low):
            if tmp.exists():
                tmp.unlink(missing_ok=True)


def _run_ffmpeg(args: list, label: str) -> None:
    proc = subprocess.run(
        ["ffmpeg", *args],
        capture_output=True,
        timeout=120,
    )
    if proc.returncode != 0:
        stderr = proc.stderr.decode() if proc.stderr else ""
        raise MixerError(f"FFmpeg {label} failed: {stderr[:300]}")
