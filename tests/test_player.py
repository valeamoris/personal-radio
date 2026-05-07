"""Tests for Player — dual mpv instances, play_with_intro, bed music."""
import builtins
import pytest
from unittest.mock import MagicMock


@pytest.fixture
def mock_mpv(mocker):
    """Mock the mpv module so Player.__init__ creates fake instances."""
    mpv_mod = MagicMock()
    # Return a fresh mock for each MPV() call
    mpv_mod.MPV.side_effect = lambda *a, **kw: MagicMock()
    original_import = builtins.__import__

    def _import(name, *args, **kwargs):
        if name == "mpv":
            return mpv_mod
        return original_import(name, *args, **kwargs)

    mocker.patch("builtins.__import__", side_effect=_import)
    return mpv_mod


@pytest.fixture
def player(mock_mpv, mocker):
    """Create a Player with mocked mpv instances. time.sleep is mocked for speed."""
    mocker.patch("time.sleep")
    from personal_radio.player import Player
    p = Player()
    # Default: make idle_active signals end immediately for fast tests
    p._music_mpv.idle_active = True
    p._tts_mpv.idle_active = True
    p._music_mpv.time_pos = 0.5  # buffered
    return p


class TestPlayerInit:
    def test_creates_two_mpv_instances(self, mock_mpv):
        from personal_radio.player import Player
        Player()
        assert mock_mpv.MPV.call_count == 2

    def test_music_mpv_has_keyboard_bindings(self, mock_mpv):
        from personal_radio.player import Player
        Player()
        music_call = mock_mpv.MPV.call_args_list[0]
        assert music_call[1]["input_default_bindings"] is True
        assert music_call[1]["input_vo_keyboard"] is True

    def test_tts_mpv_has_no_bindings(self, mock_mpv):
        from personal_radio.player import Player
        Player()
        tts_call = mock_mpv.MPV.call_args_list[1]
        assert len(tts_call[1]) == 0

    def test_events_initialized(self, player):
        assert player.skip_event is not None
        assert player.like_event is not None
        assert player._stop_event is not None

    def test_is_running(self, player):
        assert player.is_running is True


class TestPlayWithIntro:
    def test_fades_volume_to_100(self, player):
        """Volume ends at 100 after fade completes (bed → full)."""
        player._music_mpv.idle_active = False  # song still playing during fade
        player._tts_mpv.idle_active = True
        player._poll_music_idle = MagicMock(return_value=None)  # skip final idle loop
        player.play_with_intro("/tmp/tts.mp3", "http://song")
        assert player._music_mpv.volume == 100

    def test_plays_tts_on_tts_mpv(self, player):
        """TTS intro plays on the TTS mpv instance."""
        player._music_mpv.idle_active = False
        player._tts_mpv.idle_active = True
        player._poll_music_idle = MagicMock(return_value=None)
        player.play_with_intro("/tmp/tts.mp3", "http://song")
        player._tts_mpv.play.assert_called_with("/tmp/tts.mp3")

    def test_starts_music_on_music_mpv(self, player):
        """Song plays on the music mpv instance."""
        player._music_mpv.idle_active = False
        player._tts_mpv.idle_active = True
        player._poll_music_idle = MagicMock(return_value=None)
        player.play_with_intro("/tmp/tts.mp3", "http://song")
        player._music_mpv.play.assert_called_with("http://song")

    def test_no_skip_event_after_normal_playback(self, player):
        """Normal playback clears skip_event at start."""
        player._music_mpv.idle_active = False
        player._tts_mpv.idle_active = True
        player._poll_music_idle = MagicMock(return_value=None)
        player.play_with_intro("/tmp/tts.mp3", "http://song")
        assert not player.skip_event.is_set()

    def test_buffering_timeout_falls_back_to_play_song(self, player):
        """When buffering times out, falls through to direct play."""
        player._music_mpv.time_pos = None  # no buffering
        player._music_mpv.idle_active = True
        player._poll_music_idle = MagicMock(return_value=None)
        player.play_with_intro("/tmp/tts.mp3", "http://song")
        # Music should have been restarted (stop → volume=100 → play)
        player._music_mpv.stop.assert_called_once()
        assert player._music_mpv.volume == 100  # fallback volume

    def test_idle_guard_skips_fade_when_song_ended(self, player):
        """When song already ended during TTS, return without fading."""
        player._music_mpv.idle_active = True  # song finished
        player._tts_mpv.idle_active = True
        player.play_with_intro("/tmp/tts.mp3", "http://song")
        # Volume should remain unchanged (no fade ran)
        # Can't assert directly, but test verifies no crash


class TestFadeVolume:
    def test_volume_progression(self, player):
        """Volume ends at 100 after fade completes."""
        player._music_mpv.volume = 10
        player._fade_volume(from_vol=10, to_vol=100, steps=10, interval=0.01)
        # With time.sleep mocked, fade runs instantly through all steps
        assert player._music_mpv.volume == 100

    def test_aborts_on_stop_event(self, player):
        player._stop_event.set()
        player._music_mpv.volume = 10

        player._fade_volume(from_vol=10, to_vol=100, steps=10, interval=0.01)

        # fade should abort immediately without changing volume
        assert player._music_mpv.volume == 10  # unchanged


class TestWaitForBuffering:
    def test_returns_true_when_buffered(self, player):
        player._music_mpv.time_pos = 0.5
        assert player._wait_for_buffering(timeout=1.0) is True

    def test_returns_false_on_timeout(self, player):
        player._music_mpv.time_pos = None
        assert player._wait_for_buffering(timeout=0.2) is False

    def test_handles_mpv_exception(self, player):
        def raise_error():
            raise RuntimeError("mpv error")
        type(player._music_mpv).time_pos = property(raise_error)
        assert player._wait_for_buffering(timeout=0.2) is False


class TestPlaySongAfterRefactor:
    def test_uses_music_mpv(self, player):
        player._music_mpv.idle_active = True
        player._music_mpv.play = MagicMock()

        player.play_song("http://song")

        player._music_mpv.play.assert_called_once_with("http://song")

    def test_sets_volume_to_100(self, player):
        player._music_mpv.idle_active = True

        player.play_song("http://song")

        assert player._music_mpv.volume == 100


class TestPlayTts:
    def test_uses_tts_mpv(self, player):
        player._tts_mpv.play = MagicMock()
        player._tts_mpv.wait_for_playback = MagicMock(return_value=None)

        player.play_tts("/tmp/greeting.mp3")

        player._tts_mpv.play.assert_called_once_with("/tmp/greeting.mp3")


class TestStop:
    def test_terminates_both_instances(self, player):
        player.stop()

        player._music_mpv.terminate.assert_called_once()
        player._tts_mpv.terminate.assert_called_once()

    def test_sets_stop_event(self, player):
        player.stop()
        assert player._stop_event.is_set()
