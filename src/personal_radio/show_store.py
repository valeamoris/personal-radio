"""Persistence boundary for generated radio shows."""
from pathlib import Path
from collections.abc import Sequence

from personal_radio import models
from personal_radio.models import PlayableShow, RadioScript, ResolvedSong


class ShowStore:
    """Read and write the latest fully playable show."""

    def __init__(self, show_dir: Path | None = None):
        self._show_dir = show_dir

    @property
    def show_dir(self) -> Path:
        return self._show_dir or models.SHOW_DIR

    @property
    def latest_playable_path(self) -> Path:
        return self.show_dir / "latest_show_done.json"

    def save_playable_show(self, show: PlayableShow) -> Path:
        self.show_dir.mkdir(parents=True, exist_ok=True)
        self.latest_playable_path.write_text(show.model_dump_json(indent=2))
        return self.latest_playable_path

    def load_playable_show(self) -> PlayableShow | None:
        path = self.latest_playable_path
        if not path.exists():
            return None
        try:
            return PlayableShow.model_validate_json(path.read_text())
        except Exception:
            return None

    def has_playable_show(self) -> bool:
        return self.load_playable_show() is not None


def build_playable_show(
    script: RadioScript, songs: Sequence[ResolvedSong]
) -> PlayableShow:
    return PlayableShow(
        opening_greeting=script.opening_greeting,
        opening_emotion=script.opening_emotion,
        opening_emotion_scale=script.opening_emotion_scale,
        opening_context_text=script.opening_context_text,
        songs=list(songs),
        closing_words=script.closing_words,
    )
