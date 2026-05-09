"""Tests for persisted playable show storage."""
from personal_radio.models import PlayableShow, ResolvedSong
from personal_radio.show_store import ShowStore, build_playable_show


def _resolved_song() -> ResolvedSong:
    return ResolvedSong(
        title="Saved Song",
        artist="Saved Artist",
        qqmusic_id="song123",
        qqmusic_title="Saved Song",
        qqmusic_artist="Saved Artist",
        intro_script="intro",
        intro_emotion="calm",
        intro_emotion_scale=2,
        intro_context_text="context",
        play_url="https://example.com/song.mp3",
    )


def _playable_show() -> PlayableShow:
    return PlayableShow(
        opening_greeting="hello",
        opening_emotion="happy",
        opening_emotion_scale=3,
        opening_context_text="morning",
        songs=[_resolved_song()],
        closing_words="bye",
    )


def test_show_store_saves_and_loads_latest_playable_show(tmp_path):
    store = ShowStore(tmp_path)
    show = _playable_show()

    saved_path = store.save_playable_show(show)
    loaded = store.load_playable_show()

    assert saved_path == tmp_path / "latest_show_done.json"
    assert loaded == show


def test_show_store_returns_none_for_missing_or_corrupt_show(tmp_path):
    store = ShowStore(tmp_path)
    assert store.load_playable_show() is None

    store.latest_playable_path.write_text("not json")
    assert store.load_playable_show() is None


def test_build_playable_show_copies_script_metadata():
    from personal_radio.models import RadioScript, Song

    script = RadioScript(
        opening_greeting="hi",
        opening_emotion="warm",
        opening_emotion_scale=4,
        opening_context_text="context",
        songs=[Song(title="A", artist="B", intro_script="intro")],
        closing_words="later",
    )

    show = build_playable_show(script, [_resolved_song()])

    assert show.opening_greeting == "hi"
    assert show.opening_emotion == "warm"
    assert show.songs[0].qqmusic_id == "song123"
