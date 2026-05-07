"""mpv playback wrapper — audio playback, TTS queuing, skip/like handling."""
import sys
import threading
import time
from pathlib import Path

import structlog

logger = structlog.get_logger()


class Player:
    """Wraps python-mpv for song and TTS playback."""

    def __init__(self):
        import mpv
        self._mpv = mpv.MPV(
            input_default_bindings=True,
            input_vo_keyboard=True,
            osc=True,
        )
        self.skip_event = threading.Event()
        self.like_event = threading.Event()
        self._stop_event = threading.Event()
        self._stdin_thread: threading.Thread | None = None

    def start(self):
        """Start the playback engine and stdin listener."""
        self._stdin_thread = threading.Thread(
            target=self._stdin_listener, daemon=True,
        )
        self._stdin_thread.start()
        logger.info("player started")

    def stop(self):
        """Stop playback and clean up."""
        self._stop_event.set()
        self._mpv.stop()
        self._mpv.terminate()
        logger.info("player stopped")

    def _stdin_listener(self):
        """Background thread: listen for skip/like commands on stdin."""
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
        """Play a song from URL. Blocks until song ends or is skipped."""
        self.skip_event.clear()
        self.like_event.clear()

        self._mpv.play(url)
        logger.info("playing", url=url[:80])

        while True:
            if self.skip_event.is_set():
                self._mpv.stop()
                logger.info("song skipped")
                break
            if self.like_event.is_set():
                logger.info("song liked")
                self.like_event.clear()
            try:
                if self._mpv.idle_active:
                    break
            except Exception:
                break
            time.sleep(0.3)

    def play_tts(self, filepath: str) -> None:
        """Play a TTS audio file. Blocks until done."""
        self._mpv.play(filepath)
        self._mpv.wait_for_playback()
        logger.debug("TTS played", path=str(filepath))

    def segue(self, tts_path: str, song_url: str) -> None:
        """Play TTS then crossfade into the song. No silence gap."""
        self._mpv.play(tts_path)
        self._mpv.wait_for_playback()
        # Preload song with gapless/crossfade to avoid dead air
        self._mpv.volume = 0
        self._mpv.play(song_url)
        time.sleep(0.15)  # let mpv buffer the first audio frames
        self._mpv.volume = 100

    def skip_current(self):
        """Signal to skip the current song."""
        self.skip_event.set()

    @property
    def is_running(self) -> bool:
        return self._mpv is not None
