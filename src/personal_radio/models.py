"""Pydantic models for DJ script contract and show state."""
from pathlib import Path

from pydantic import BaseModel, Field

FEELUOWN_HOME = Path.home() / ".FeelUOwn"
SHOW_DIR = FEELUOWN_HOME / "data" / "personal_radio" / "shows"


class Song(BaseModel):
    title: str
    artist: str
    intro_script: str = Field(default="", max_length=300)
    intro_emotion: str = ""
    intro_emotion_scale: int = 0
    intro_context_text: str = ""
    outro_script: str = Field(default="", max_length=200)


class RadioScript(BaseModel):
    opening_greeting: str
    opening_emotion: str = ""
    opening_emotion_scale: int = 0
    opening_context_text: str = ""
    songs: list[Song] = Field(min_length=1, max_length=10)
    closing_words: str

    @classmethod
    def from_llm_json(cls, data: dict) -> "RadioScript":
        if "opening_greeting" not in data and "greeting" in data:
            data["opening_greeting"] = data.pop("greeting")
        if "songs" not in data and "tracks" in data:
            data["songs"] = data.pop("tracks")
        for i, song in enumerate(data.get("songs", [])):
            if "intro_script" not in song and "intro" in song:
                song["intro_script"] = song.pop("intro")
            if "outro_script" not in song and "outro" in song:
                song["outro_script"] = song.pop("outro")
            song.setdefault("outro_script", "")
        return cls.model_validate(data)

    def to_showfile(self, stage: str = "llm") -> Path:
        """Save show state. stage: 'llm' (after LLM), 'search' (after song search),
        'playurl' (after play URL resolution), 'done' (fully playable)."""
        SHOW_DIR.mkdir(parents=True, exist_ok=True)
        path = SHOW_DIR / f"latest_show_{stage}.json"
        path.write_text(self.model_dump_json(indent=2))
        return path

    @classmethod
    def from_showfile(cls, stage: str = "playurl") -> "RadioScript | None":
        """Load the saved show state. Tries 'done' first, then the requested stage."""
        for s in (stage, "llm"):
            path = SHOW_DIR / f"latest_show_{s}.json"
            if not path.exists():
                continue
            try:
                return cls.model_validate_json(path.read_text())
            except Exception:
                continue
        return None


class ResolvedSong(BaseModel):
    """A song that has been matched to a QQ Music track with play URL."""
    title: str
    artist: str
    qqmusic_id: str
    qqmusic_title: str
    qqmusic_artist: str
    intro_script: str = ""
    intro_emotion: str = ""
    intro_emotion_scale: int = 0
    intro_context_text: str = ""
    outro_script: str = ""
    play_url: str = ""


class PlayableShow(BaseModel):
    """Fully resolved show with play URLs. Saved at stage 'done' for instant resume."""
    opening_greeting: str
    opening_emotion: str = ""
    opening_emotion_scale: int = 0
    opening_context_text: str = ""
    songs: list[ResolvedSong]
    closing_words: str

    def to_showfile(self) -> Path:
        from personal_radio.show_store import ShowStore
        return ShowStore().save_playable_show(self)

    @classmethod
    def from_showfile(cls) -> "PlayableShow | None":
        from personal_radio.show_store import ShowStore
        return ShowStore().load_playable_show()
