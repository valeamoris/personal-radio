"""Pydantic models for DJ script contract and show state."""
from pathlib import Path

from pydantic import BaseModel, Field

SHOW_DIR = Path("data/shows")


class Song(BaseModel):
    title: str
    artist: str
    intro_script: str = Field(default="", max_length=300)
    outro_script: str = Field(default="", max_length=200)


class RadioScript(BaseModel):
    opening_greeting: str
    songs: list[Song] = Field(min_length=1, max_length=10)
    closing_words: str

    @classmethod
    def from_llm_json(cls, data: dict) -> "RadioScript":
        """Parse LLM JSON response, normalizing common LLM quirks."""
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

    def to_showfile(self) -> Path:
        """Save the fully-resolved show JSON to disk so --resume skips all prep."""
        SHOW_DIR.mkdir(parents=True, exist_ok=True)
        path = SHOW_DIR / "latest_show.json"
        path.write_text(self.model_dump_json(indent=2))
        return path

    @classmethod
    def from_showfile(cls) -> "RadioScript | None":
        """Load the last saved show, if available."""
        path = SHOW_DIR / "latest_show.json"
        if not path.exists():
            return None
        try:
            return cls.model_validate_json(path.read_text())
        except Exception:
            return None
