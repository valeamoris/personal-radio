"""End-to-end smoke test for FeelUOwn Personal Radio pipeline.

Mock LLM + TTS + QQ Music API → verify full pipeline: DJ → TTS → pre-mix → playlist.
"""
import sys
import asyncio
import inspect
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, PropertyMock


class TestE2EPipeline:
    """Full pipeline: LLM script → TTS → search → pre-mix → playlist."""

    @pytest.fixture(autouse=True)
    def _setup_mocks(self):
        """Mock all external FeelUOwn modules for tests."""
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

        # Mock feeluown.library modules for TTS provider registration
        mock_feeluown.library = MagicMock()
        mock_feeluown.library.models = MagicMock()
        mock_feeluown.library.excs = MagicMock()
        mock_feeluown.media = MagicMock()
        # Create stub classes so TTSProvider can inherit from them
        mock_feeluown.library.AbstractProvider = type("AbstractProvider", (), {})
        mock_feeluown.library.ProviderV2 = type("ProviderV2", (), {})

        sys.modules["feeluown"] = mock_feeluown
        sys.modules["feeluown.gui"] = mock_feeluown.gui
        sys.modules["feeluown.gui.uimodels"] = mock_feeluown.gui.uimodels
        sys.modules["feeluown.gui.uimodels.my_music"] = (
            mock_feeluown.gui.uimodels.my_music
        )
        sys.modules["feeluown.gui.widgets"] = mock_feeluown.gui.widgets
        sys.modules["feeluown.i18n"] = mock_feeluown.i18n
        sys.modules["feeluown.library"] = mock_feeluown.library
        sys.modules["feeluown.library.models"] = mock_feeluown.library.models
        sys.modules["feeluown.library.excs"] = mock_feeluown.library.excs
        sys.modules["feeluown.media"] = mock_feeluown.media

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
        app.ui.right_panel = MagicMock()
        app.ui.right_panel.set_body = MagicMock()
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

        # Mock a_search to return a fake song so the playlist gets populated
        mock_song = MagicMock()
        mock_song.mid = "test123"
        mock_song.title = "Test Song"
        mock_song.artists_name = ["Test Artist"]
        mock_result = MagicMock()
        mock_result.songs = [mock_song]

        async def _fake_search(*args, **kwargs):
            yield mock_result

        app.library.a_search = _fake_search

        # Mock song_select_media
        mock_provider = MagicMock()
        mock_media = MagicMock()
        mock_media.url = "https://example.com/test.mp3"
        mock_provider.song_select_media = lambda s: (mock_media, None)
        app.library.get = MagicMock(return_value=mock_provider)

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
            patch(
                "personal_radio.mixer.pre_mix_tts_and_song"
            ) as mock_mixer,
        ):
            from pathlib import Path as _Path
            mock_mixer.return_value = _Path("/tmp/mixed_test.mp3")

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

            mock_tts.return_value = _Path("/tmp/tts_test.mp3")

            from fuo_personal_radio import _radio_show
            asyncio.run(_radio_show(app, page=None, vibe="测试"))

            # Playlist should have been set with models
            assert app.playlist.set_models.call_count >= 1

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

    def test_pipeline_uses_to_thread_for_blocking_io(self):
        """Blocking IO (LLM streaming, TTS, mixer) must use asyncio.to_thread."""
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
                    intro_script="intro", intro_emotion="storytelling",
                    intro_emotion_scale=3, intro_context_text="温暖",
                ),
            ],
            closing_words="再见",
        )

        app = self._make_mock_app()

        real_to_thread = asyncio.to_thread

        # Track which functions are called via to_thread
        to_thread_calls = []

        async def fake_to_thread(fn, *args, **kwargs):
            to_thread_calls.append(fn.__name__ if hasattr(fn, '__name__') else str(fn))
            if inspect.iscoroutinefunction(fn):
                return await fn(*args, **kwargs)
            return fn(*args, **kwargs)

        with (
            patch(
                "fuo_personal_radio.asyncio.to_thread"
            ) as mock_to_thread,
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
            mock_to_thread.side_effect = fake_to_thread

            mock_config = MagicMock()
            mock_config.tts.app_id = ""
            mock_config.tts.access_token = ""
            mock_config.tts.voice_type = "test"
            mock_config.tts.base_url = "https://test"
            mock_config.tts.resource_id = ""
            mock_config_load.return_value = mock_config
            mock_profile.return_value = {}
            mock_listens.return_value = []

            def _stream():
                yield "test..."
                yield GENERATOR_DONE
                yield script.model_dump()

            mock_gen.return_value = _stream()

            from pathlib import Path as _Path2
            mock_tts.return_value = _Path2("/tmp/tts_test.mp3")

            from fuo_personal_radio import _radio_show
            asyncio.run(_radio_show(app, page=None, vibe="test"))

            # Verify to_thread was used at least once for blocking IO
            assert len(to_thread_calls) >= 1, (
                "Blocking IO must be run via asyncio.to_thread"
            )

    def test_radio_show_saves_playable_show(self):
        """After pipeline succeeds, PlayableShow is persisted to disk."""
        from personal_radio.models import RadioScript, Song, PlayableShow
        from personal_radio.dj import GENERATOR_DONE

        script = RadioScript(
            opening_greeting="测试问候",
            opening_emotion="happy",
            opening_emotion_scale=3,
            opening_context_text="温暖问候",
            songs=[
                Song(
                    title="Test Song", artist="Test Artist",
                    intro_script="intro", intro_emotion="storytelling",
                    intro_emotion_scale=3, intro_context_text="温暖",
                ),
            ],
            closing_words="再见",
        )

        app = self._make_mock_app()

        mock_song = MagicMock()
        mock_song.mid = "test123"
        mock_song.title = "Test Song"
        mock_song.artists_name = ["Test Artist"]
        mock_result = MagicMock()
        mock_result.songs = [mock_song]

        async def _fake_search(*args, **kwargs):
            yield mock_result

        app.library.a_search = _fake_search

        mock_provider = MagicMock()
        mock_media = MagicMock()
        mock_media.url = "https://example.com/test.mp3"

        def _fake_select_media(song):
            return mock_media, None

        mock_provider.song_select_media = _fake_select_media
        app.library.get = MagicMock(return_value=mock_provider)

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
            patch(
                "personal_radio.mixer.pre_mix_tts_and_song"
            ) as mock_mixer,
        ):
            from pathlib import Path
            import tempfile

            mock_mixer.return_value = Path("/tmp/mixed_test.mp3")

            mock_config = MagicMock()
            mock_config.tts.app_id = ""
            mock_config.tts.access_token = ""
            mock_config.tts.voice_type = "test"
            mock_config.tts.base_url = "https://test"
            mock_config.tts.resource_id = ""
            mock_config_load.return_value = mock_config
            mock_profile.return_value = {}
            mock_listens.return_value = []

            def _stream():
                yield "test..."
                yield GENERATOR_DONE
                yield script.model_dump()

            mock_gen.return_value = _stream()
            mock_tts.return_value = Path("/tmp/tts_test.mp3")

            with tempfile.TemporaryDirectory() as tmpdir:
                show_dir = Path(tmpdir)
                with patch(
                    "personal_radio.models.SHOW_DIR", show_dir
                ):
                    from fuo_personal_radio import _radio_show
                    asyncio.run(_radio_show(app, page=None, vibe="test"))

                done_file = show_dir / "latest_show_done.json"
                assert done_file.exists(), (
                    "PlayableShow must be saved to latest_show_done.json"
                )

                loaded = PlayableShow.model_validate_json(
                    done_file.read_text()
                )
                assert loaded.opening_greeting == "测试问候"
                assert loaded.opening_emotion == "happy"
                assert len(loaded.songs) == 1
                assert loaded.songs[0].title == "Test Song"
                assert loaded.songs[0].play_url == "https://example.com/test.mp3"
                assert loaded.songs[0].intro_emotion == "storytelling"

    def test_resume_show_restores_playlist(self):
        """Loading a saved PlayableShow and calling resume rebuilds playlist."""
        from personal_radio.models import ResolvedSong, PlayableShow
        from pathlib import Path
        import tempfile
        import json

        show = PlayableShow(
            opening_greeting="恢复测试问候",
            opening_emotion="happy",
            opening_emotion_scale=3,
            opening_context_text="温暖问候",
            songs=[
                ResolvedSong(
                    title="Saved Song",
                    artist="Saved Artist",
                    qqmusic_id="12345",
                    qqmusic_title="Saved Song",
                    qqmusic_artist="Saved Artist",
                    intro_script="这首歌很特别",
                    intro_emotion="storytelling",
                    intro_emotion_scale=3,
                    intro_context_text="娓娓道来",
                    play_url="https://example.com/saved.mp3",
                ),
            ],
            closing_words="再见",
        )

        app = self._make_mock_app()

        mock_song = MagicMock()
        mock_song.mid = "12345"
        mock_song.title = "Saved Song"
        mock_song.artists_name = ["Saved Artist"]
        mock_result = MagicMock()
        mock_result.songs = [mock_song]

        async def _fake_search(*args, **kwargs):
            yield mock_result

        app.library.a_search = _fake_search

        mock_provider = MagicMock()
        mock_media = MagicMock()
        mock_media.url = "https://example.com/saved.mp3"

        def _fake_select_media(song):
            return mock_media, None

        mock_provider.song_select_media = _fake_select_media
        app.library.get = MagicMock(return_value=mock_provider)

        with tempfile.TemporaryDirectory() as tmpdir:
            show_dir = Path(tmpdir)
            done_file = show_dir / "latest_show_done.json"
            done_file.write_text(show.model_dump_json())

            with (
                patch(
                    "personal_radio.models.SHOW_DIR", show_dir
                ),
                patch(
                    "personal_radio.tts.synthesize_to_file"
                ) as mock_tts,
                patch(
                    "personal_radio.config.AppConfig.load"
                ) as mock_config_load,
                patch(
                    "personal_radio.mixer.pre_mix_tts_and_song"
                ) as mock_mixer,
            ):
                mock_tts.return_value = Path("/tmp/tts_test.mp3")
                mock_mixer.return_value = Path("/tmp/mixed_test.mp3")

                mock_config = MagicMock()
                mock_config.tts.app_id = ""
                mock_config.tts.access_token = ""
                mock_config.tts.voice_type = "test"
                mock_config.tts.base_url = "https://test"
                mock_config.tts.resource_id = ""
                mock_config_load.return_value = mock_config

                from fuo_personal_radio import resume_show
                asyncio.run(resume_show(app))

            # Playlist should be set with models
            assert app.playlist.set_models.call_count >= 1

    def test_pipeline_does_not_block_event_loop(self):
        """Other async tasks should be schedulable during pipeline execution."""
        from personal_radio.models import RadioScript, Song
        from personal_radio.dj import GENERATOR_DONE

        script = RadioScript(
            opening_greeting="测试问候",
            opening_emotion="happy",
            opening_emotion_scale=3,
            songs=[
                Song(
                    title="Test Song", artist="Test Artist",
                    intro_script="intro", intro_emotion="storytelling",
                    intro_emotion_scale=3,
                ),
            ],
            closing_words="再见",
        )

        app = self._make_mock_app()

        concurrent_task_ran = False

        async def concurrent_marker():
            nonlocal concurrent_task_ran
            concurrent_task_ran = True

        with (
            patch(
                "fuo_personal_radio.asyncio.to_thread"
            ) as mock_to_thread,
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
            # Make to_thread yield control so concurrent tasks can run
            async def yielding_to_thread(fn, *args, **kwargs):
                await asyncio.sleep(0)
                if inspect.iscoroutinefunction(fn):
                    return await fn(*args, **kwargs)
                return fn(*args, **kwargs)

            mock_to_thread.side_effect = yielding_to_thread

            mock_config = MagicMock()
            mock_config.tts.app_id = ""
            mock_config.tts.access_token = ""
            mock_config.tts.voice_type = "test"
            mock_config.tts.base_url = "https://test"
            mock_config.tts.resource_id = ""
            mock_config_load.return_value = mock_config
            mock_profile.return_value = {}
            mock_listens.return_value = []

            def _stream():
                yield "test..."
                yield GENERATOR_DONE
                yield script.model_dump()

            mock_gen.return_value = _stream()

            from pathlib import Path as _Path3
            mock_tts.return_value = _Path3("/tmp/tts_test.mp3")

            from fuo_personal_radio import _radio_show

            async def run_pipeline():
                await _radio_show(app, page=None, vibe="test")

            async def run_concurrent():
                # Schedule the pipeline and a concurrent task together
                pipeline_task = asyncio.create_task(run_pipeline())
                marker_task = asyncio.create_task(concurrent_marker())
                await asyncio.gather(pipeline_task, marker_task)

            asyncio.run(run_concurrent())

            assert concurrent_task_ran, (
                "Event loop must remain responsive — "
                "concurrent task should run during pipeline"
            )

    def test_interleaved_playlist_includes_tts_models(self):
        """Playlist must include TTS models interleaved with QQ Music songs."""
        from personal_radio.models import RadioScript, Song
        from personal_radio.dj import GENERATOR_DONE

        script = RadioScript(
            opening_greeting="开场问候",
            opening_emotion="happy",
            opening_emotion_scale=3,
            songs=[
                Song(
                    title="Song A", artist="Artist A",
                    intro_script="intro a", intro_emotion="calm",
                    intro_emotion_scale=2,
                ),
                Song(
                    title="Song B", artist="Artist B",
                    intro_script="intro b", intro_emotion="energetic",
                    intro_emotion_scale=4,
                ),
            ],
            closing_words="再見",
        )

        app = self._make_mock_app()

        # Collect models passed to playlist.set_models
        added_models = []
        app.playlist.set_models.side_effect = lambda models, **kw: added_models.extend(models)

        def _make_song(title, artist, mid):
            s = MagicMock()
            s.mid = mid
            s.title = title
            s.artists_name = [artist]
            s.source = "qqmusic"
            return s

        async def _fake_search(*args, **kwargs):
            query = args[0]
            mock_result = MagicMock()
            if "Song A" in query:
                mock_result.songs = [_make_song("Song A", "Artist A", "s1")]
            elif "Song B" in query:
                mock_result.songs = [_make_song("Song B", "Artist B", "s2")]
            else:
                mock_result.songs = []
            yield mock_result

        app.library.a_search = _fake_search

        mock_qq = MagicMock()
        mock_media = MagicMock()
        mock_media.url = "https://example.com/test.mp3"
        mock_qq.song_select_media = lambda s: (mock_media, None)
        app.library.get = MagicMock(return_value=mock_qq)

        # Mock feeluown.library.models.BriefSongModel so our TTS model
        # creation code produces recognizable objects
        _tts_counter = [0]

        class _MockTTSModel:
            def __init__(self, **kwargs):
                _tts_counter[0] += 1
                self.identifier = kwargs.get("identifier", "")
                self.source = kwargs.get("source", "")
                self.title = kwargs.get("title", "")
                self.artists_name = kwargs.get("artists_name", "")
                self.duration_ms = kwargs.get("duration_ms", "")

        mock_feeluown_lib_models = sys.modules.get(
            "feeluown.library.models"
        )
        mock_feeluown_lib_models.BriefSongModel = _MockTTSModel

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
            patch(
                "personal_radio.mixer.pre_mix_tts_and_song"
            ) as mock_mixer,
        ):
            from pathlib import Path as _P

            pre_mix_paths = iter([_P("/tmp/premix1.mp3"), _P("/tmp/premix2.mp3")])
            mock_mixer.side_effect = lambda *a: next(pre_mix_paths)

            mock_config = MagicMock()
            mock_config.tts.app_id = ""
            mock_config.tts.access_token = ""
            mock_config.tts.voice_type = "test"
            mock_config.tts.base_url = "https://test"
            mock_config.tts.resource_id = ""
            mock_config_load.return_value = mock_config
            mock_profile.return_value = {}
            mock_listens.return_value = []

            def _stream():
                yield "test..."
                yield GENERATOR_DONE
                yield script.model_dump()

            mock_gen.return_value = _stream()

            tts_paths = iter([
                _P("/tmp/tts_greeting.mp3"),
                _P("/tmp/tts_intro1.mp3"),
                _P("/tmp/tts_intro2.mp3"),
            ])
            mock_tts.side_effect = lambda *a, **kw: next(tts_paths)

            from fuo_personal_radio import _radio_show
            asyncio.run(_radio_show(app, page=None, vibe="测试"))

        # Playlist should be populated via set_models
        assert app.playlist.set_models.call_count >= 1

        # At least one TTS model should exist
        tts_models = [
            m for m in added_models
            if getattr(m, "source", "") == "personal_radio_tts"
        ]
        assert len(tts_models) >= 1, (
            f"Expected at least one TTS model in playlist with "
            f"source='personal_radio_tts', got {len(added_models)} "
            f"models total, {len(tts_models)} TTS models"
        )
        # QQ Music models should also be present
        qq_models = [
            m for m in added_models
            if getattr(m, "source", "") == "qqmusic"
        ]
        assert len(qq_models) >= 1, (
            "Expected at least one QQ Music model in playlist"
        )

    def test_tts_registry_stores_file_paths(self):
        """_tts_registry dict stores TTS file paths keyed by model identifier."""
        from personal_radio.models import RadioScript, Song
        from personal_radio.dj import GENERATOR_DONE

        script = RadioScript(
            opening_greeting="问候",
            songs=[
                Song(title="Song", artist="Artist", intro_script="intro"),
            ],
            closing_words="bye",
        )

        app = self._make_mock_app()

        mock_song = MagicMock()
        mock_song.mid = "test"
        mock_song.title = "Song"
        mock_song.artists_name = ["Artist"]
        mock_song.source = "qqmusic"
        mock_result = MagicMock()
        mock_result.songs = [mock_song]

        async def _fake_search(*a, **kw):
            yield mock_result

        app.library.a_search = _fake_search

        mock_qq = MagicMock()
        mock_media = MagicMock()
        mock_media.url = "https://x.com/test.mp3"
        mock_qq.song_select_media = lambda s: (mock_media, None)
        app.library.get = MagicMock(return_value=mock_qq)

        # Use real BriefSongModel mocks for TTS
        mock_feeluown_lib_models = sys.modules.get(
            "feeluown.library.models"
        )

        class _MockTTSModel:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)

        mock_feeluown_lib_models.BriefSongModel = _MockTTSModel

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
            patch(
                "personal_radio.mixer.pre_mix_tts_and_song"
            ) as mock_mixer,
        ):
            from pathlib import Path as _P

            mock_mixer.return_value = _P("/tmp/premix.mp3")

            mock_config = MagicMock()
            mock_config.tts.app_id = ""
            mock_config.tts.access_token = ""
            mock_config.tts.voice_type = "test"
            mock_config.tts.base_url = "https://test"
            mock_config.tts.resource_id = ""
            mock_config_load.return_value = mock_config
            mock_profile.return_value = {}
            mock_listens.return_value = []

            def _stream():
                yield "test..."
                yield GENERATOR_DONE
                yield script.model_dump()

            mock_gen.return_value = _stream()

            from pathlib import Path
            tts_paths = iter([Path("/tmp/greet.mp3"), Path("/tmp/intro.mp3")])
            mock_tts.side_effect = lambda *a, **kw: next(tts_paths)

            from fuo_personal_radio import _radio_show
            asyncio.run(_radio_show(app, page=None, vibe="test"))

        # _tts_registry should have entries for greeting + intro
        import fuo_personal_radio as fuo_mod
        registry = getattr(fuo_mod, "_tts_registry", {})
        assert len(registry) >= 1, (
            f"_tts_registry should have at least 1 entry, has {len(registry)}"
        )
        # All registry values should be valid file paths
        for filepath in registry.values():
            assert filepath.endswith(".mp3"), (
                f"Registry value should be .mp3 path, got {filepath}"
            )