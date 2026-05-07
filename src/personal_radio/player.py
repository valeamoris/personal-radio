"""mpv playback wrapper — audio playback, TTS queuing, skip/like handling."""
import sys
import threading
import time

import structlog

logger = structlog.get_logger()


class Player:
    """Wraps python-mpv for song and TTS playback."""

    def __init__(self):
        import mpv
        self._music_mpv = mpv.MPV(
            input_default_bindings=True,
            input_vo_keyboard=True,
            osc=True,
        )
        self._tts_mpv = mpv.MPV()
        self.skip_event = threading.Event()
        self.like_event = threading.Event()
        self._stop_event = threading.Event()
        self._stdin_thread: threading.Thread | None = None

    def start(self):
        self._stdin_thread = threading.Thread(
            target=self._stdin_listener, daemon=True,
        )
        self._stdin_thread.start()
        logger.info("player started")

    def stop(self):
        self._stop_event.set()
        self._music_mpv.stop()
        self._tts_mpv.stop()
        self._music_mpv.terminate()
        self._tts_mpv.terminate()
        logger.info("player stopped")

    def _stdin_listener(self):
        try:
            while not self._stop_event.is_set():
                ch = sys.stdin.read(1)
                if not ch:
                    break
                if ch == "s":
                    self.skip_event.set()
                elif ch == "l":
                    self.like_event.set()
        except (EOFError, OSError):
            pass

    def play_song(self, url: str) -> None:
        self.skip_event.clear()
        self.like_event.clear()
        self._music_mpv.volume = 100
        self._music_mpv.play(url)
        logger.info("playing", url=url[:80])
        while not self._stop_event.is_set():
            if self.skip_event.is_set():
                self._music_mpv.stop()
                logger.info("song skipped")
                break
            if self.like_event.is_set():
                logger.info("song liked")
                self.like_event.clear()
            try:
                if self._music_mpv.idle_active:
                    break
            except Exception:
                break
            time.sleep(0.3)

    def play_tts(self, filepath: str) -> None:
        self._tts_mpv.play(filepath)
        self._tts_mpv.wait_for_playback()
        logger.debug("TTS played", path=str(filepath))

    def play_with_intro(self, tts_path: str, song_url: str) -> None:
        """Play DJ intro over quiet music bed, then fade song to full volume.

        Blocking. Returns when the song finishes or user skips.
        """
        self.skip_event.clear()
        self.like_event.clear()

        self._music_mpv.volume = 10
        self._music_mpv.play(song_url)

        if not self._wait_for_buffering(timeout=5.0):
            logger.info("song buffering timed out, falling back to direct play")
            self._music_mpv.stop()
            self._music_mpv.volume = 100
            self._music_mpv.play(song_url)
            # Fall through to the post-song idle loop
            self._poll_music_idle()
            return

        self._tts_mpv.play(tts_path)

        # Poll for TTS end, checking skip_event every ~300ms
        while not self._stop_event.is_set():
            if self.skip_event.is_set():
                self._tts_mpv.stop()
                break
            try:
                if self._tts_mpv.idle_active:
                    break
            except Exception:
                break
            time.sleep(0.3)

        # Skip during TTS: abort and return
        if self.skip_event.is_set():
            self._music_mpv.stop()
            return

        # Song may have finished during a long TTS intro
        try:
            if self._music_mpv.idle_active:
                return
        except Exception:
            return

        # Smooth fade from bed to full volume
        self._fade_volume(from_vol=10, to_vol=100, steps=10, interval=0.15)

        # Wait for song end with skip/like handling
        self._poll_music_idle()

    def _poll_music_idle(self) -> None:
        """Poll _music_mpv until idle, skip, or stop."""
        while not self._stop_event.is_set():
            if self.skip_event.is_set():
                self._music_mpv.stop()
                logger.info("song skipped")
                break
            if self.like_event.is_set():
                logger.info("song liked")
                self.like_event.clear()
            try:
                if self._music_mpv.idle_active:
                    break
            except Exception:
                break
            time.sleep(0.3)

    def _wait_for_buffering(self, timeout: float = 5.0) -> bool:
        """Poll time_pos until the song starts playing. Returns True if buffered."""
        for _ in range(int(timeout / 0.1)):
            try:
                if self._music_mpv.time_pos is not None:
                    return True
            except Exception:
                pass
            time.sleep(0.1)
        return False

    def _fade_volume(self, from_vol: int, to_vol: int, steps: int, interval: float) -> None:
        """Gradually smooth volume, aborting on skip or stop."""
        for i in range(1, steps + 1):
            if self.skip_event.is_set() or self._stop_event.is_set():
                break
            vol = from_vol + (to_vol - from_vol) * i // steps
            self._music_mpv.volume = vol
            time.sleep(interval)

    def skip_current(self):
        self.skip_event.set()

    @property
    def is_running(self) -> bool:
        return self._music_mpv is not None
