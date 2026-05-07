"""End-to-end smoke test for FeelUOwn Personal Radio pipeline.

Mock LLM + TTS + QQ Music API → verify full pipeline: DJ → TTS → pre-mix → playlist.
"""
import sys
import asyncio
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, PropertyMock


class TestE2EPipeline:
    """Full pipeline: LLM script → TTS → search → pre-mix → playlist."""

    @pytest.fixture(autouse=True)
    def _setup_mocks(self):
        """Mock all external systems."""
        mock_feeluown = MagicMock()
        mock_feeluown.gui = MagicMock()
        mock_feeluown.gui.uimodels = MagicMock()
        mock_feeluown.gui.uimodels.my_music = MagicMock()
        mock_feeluown.gui.uimodels.my_music.MyMusicUiManager = MagicMock()
        mock_feeluown.gui.uimodels.my_music.MyMusicUiManager.create_item = (
            MagicMock(return_value=MagicMock())
        )
        mock_feeluown.gui.widgets = MagicMock()
        mock_feeluown.i18n = MagicMock()
        mock_feeluown.i18n.t = lambda x: x

        sys.modules["feeluown"] = mock_feeluown
        sys.modules["feeluown.gui"] = mock_feeluown.gui
        sys.modules["feeluown.gui.uimodels"] = mock_feeluown.gui.uimodels
        sys.modules["feeluown.gui.uimodels.my_music"] = (
            mock_feeluown.gui.uimodels.my_music
        )
        sys.modules["feeluown.gui.widgets"] = mock_feeluown.gui.widgets
        sys.modules["feeluown.i18n"] = mock_feeluown.i18n

        yield

        for mod in list(sys.modules):
            if mod.startswith("feeluown") or mod == "fuo_personal_radio":
                del sys.modules[mod]

    def _make_mock_app(self):
        app = MagicMock()
        app.playlist = MagicMock()
        app.playlist.add = MagicMock()
        app.playlist.clear = MagicMock()
        app.playlist.play = MagicMock()
        app.library = MagicMock()
        app.library.a_search = AsyncMock(return_value=iter([]))
        app.mymusic_uimgr = MagicMock()
        app.mymusic_uimgr.add_item = MagicMock()
        app.mymusic_uimgr.clear = MagicMock()
        type(app.mymusic_uimgr).model = PropertyMock()
        app.config = MagicMock()
        app.hotkey_manager = MagicMock()
        app.hotkey_manager.register = MagicMock()
        app.browser = MagicMock()
        app.ui = MagicMock()
        app.mode = 0x0002
        return app

    def test_radio_show_with_mock_llm(self):
        """Pipeline clears playlist, generates TTS, adds to playlist."""
        from personal_radio.models import RadioScript, Song
        from personal_radio.dj import GENERATOR_DONE

        script = RadioScript(
            opening_greeting="测试问候",
            opening_emotion="happy",
            opening_emotion_scale=3,
            opening_context_text="温暖问候",
            songs=[
                Song(
                    title="Test Song", artist="Test Artist",
                    intro_script="这首歌很棒", intro_emotion="storytelling",
                    intro_emotion_scale=3, intro_context_text="娓娓道来",
                ),
            ],
            closing_words="再见"
        )

        app = self._make_mock_app()

        # Patch the imports inside _radio_show
        with (
            patch(
                "personal_radio.dj.generate_script_streaming"
            ) as mock_gen,
            patch(
                "personal_radio.tts.synthesize_to_file"
            ) as mock_tts,
            patch(
                "personal_radio.config.AppConfig.load"
            ) as mock_config_load,
            patch(
                "personal_radio.memory.get_conn"
            ) as mock_conn,
            patch(
                "personal_radio.memory.load_profile"
            ) as mock_profile,
            patch(
                "personal_radio.memory.get_recent_listens"
            ) as mock_listens,
        ):
            mock_config = MagicMock()
            mock_config.tts.app_id = "test_app"
            mock_config.tts.access_token = "test_token"
            mock_config.tts.voice_type = "BV701_streaming"
            mock_config.tts.base_url = "https://test.api"
            mock_config.tts.resource_id = ""
            mock_config_load.return_value = mock_config

            mock_profile.return_value = {}
            mock_listens.return_value = []

            def _stream():
                yield "测试..."
                yield GENERATOR_DONE
                yield script.model_dump()

            mock_gen.return_value = _stream()

            from pathlib import Path
            mock_tts.return_value = Path("/tmp/tts_test.mp3")

            from fuo_personal_radio import _radio_show
            asyncio.run(_radio_show(app, page=None, vibe="测试"))

            # Playlist should have been cleared
            app.playlist.clear.assert_called_once()
            # Items should have been added
            assert app.playlist.add.call_count >= 1

    def test_mixer_is_importable(self):
        """Verify mixer module is importable and has expected API."""
        from personal_radio.mixer import pre_mix_tts_and_song, FFmpegNotFound
        assert callable(pre_mix_tts_and_song)
        assert issubclass(FFmpegNotFound, RuntimeError)

    def test_e2e_models_roundtrip(self):
        """RadioScript can be created from LLM dict and serialized."""
        from personal_radio.models import RadioScript, Song
        data = {
            "opening_greeting": "测试",
            "songs": [
                {"title": "Test", "artist": "Tester",
                 "intro_script": "intro", "outro_script": ""}
            ],
            "closing_words": "再见",
        }
        script = RadioScript.from_llm_json(data)
        assert len(script.songs) == 1
        assert script.songs[0].title == "Test"
        serialized = script.model_dump_json()
        assert "Test" in serialized
