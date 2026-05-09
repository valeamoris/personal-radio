"""Tests for Personal Radio FeelUOwn DJ Plugin."""
import functools
import sys
import pytest
from unittest.mock import patch, MagicMock, PropertyMock


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_feeluown_imports():
    """Mock feeluown imports so tests can run in project Python without FeelUOwn."""
    mock_feeluown = MagicMock()
    mock_feeluown.gui = MagicMock()
    mock_feeluown.gui.uimodels = MagicMock()
    mock_feeluown.gui.uimodels.my_music = MagicMock()
    mock_feeluown.gui.uimodels.my_music.MyMusicUiManager = MagicMock()
    mock_feeluown.gui.uimodels.my_music.MyMusicUiManager.create_item = MagicMock(
        return_value=MagicMock()
    )
    mock_feeluown.gui.widgets = MagicMock()
    mock_feeluown.gui.widgets.AIButton = MagicMock()
    mock_feeluown.i18n = MagicMock()
    mock_feeluown.i18n.t = lambda x: x
    mock_feeluown.library = MagicMock()
    mock_feeluown.library.models = MagicMock()
    mock_feeluown.library.excs = MagicMock()
    mock_feeluown.media = MagicMock()
    # Create stub classes so TTSProvider can inherit from them
    mock_feeluown.library.AbstractProvider = type("AbstractProvider", (), {})
    mock_feeluown.library.ProviderV2 = type("ProviderV2", (), {})
    return mock_feeluown


# ---------------------------------------------------------------------------
# TestDJPlugin — tests runnable in project Python via mocking
# ---------------------------------------------------------------------------

class TestDJPlugin:
    """Test fuo_personal_radio plugin lifecycle."""

    @pytest.fixture
    def mock_app(self):
        app = MagicMock()
        app.library = MagicMock()
        app.playlist = MagicMock()
        app.mymusic_uimgr = MagicMock()
        app.mymusic_uimgr.add_item = MagicMock()
        app.mymusic_uimgr.clear = MagicMock()
        type(app.mymusic_uimgr).model = PropertyMock()
        app.config = MagicMock()
        app.hotkey_manager = MagicMock()
        app.hotkey_manager.register = MagicMock()
        app.ui = MagicMock()
        app.ui.left_panel = MagicMock()
        app.ui.left_panel.my_music_con = MagicMock()
        app.mode = 0x0002
        return app

    @pytest.fixture(autouse=True)
    def _setup(self):
        """Mock feeluown so plugin can import."""
        mock = _mock_feeluown_imports()
        sys.modules["feeluown"] = mock
        sys.modules["feeluown.gui"] = mock.gui
        sys.modules["feeluown.gui.uimodels"] = mock.gui.uimodels
        sys.modules["feeluown.gui.uimodels.my_music"] = (
            mock.gui.uimodels.my_music
        )
        sys.modules["feeluown.gui.widgets"] = mock.gui.widgets
        sys.modules["feeluown.i18n"] = mock.i18n
        sys.modules["feeluown.library"] = mock.library
        sys.modules["feeluown.library.models"] = mock.library.models
        sys.modules["feeluown.library.excs"] = mock.library.excs
        sys.modules["feeluown.media"] = mock.media
        yield
        for mod in list(sys.modules):
            if mod.startswith("feeluown") or mod == "fuo_personal_radio":
                del sys.modules[mod]

    def test_has_plugin_metadata(self):
        import fuo_personal_radio
        assert fuo_personal_radio.__alias__ == "personal_radio"
        assert fuo_personal_radio.__desc__ == "AI DJ 个人电台"
        assert fuo_personal_radio.__version__ == "0.1.0"

    def test_enable_registers_sidebar_item(self, mock_app):
        import fuo_personal_radio
        fuo_personal_radio.enable(mock_app)
        mock_app.mymusic_uimgr.add_item.assert_called_once()

    def test_enable_second_time_is_noop(self, mock_app):
        """Second enable is ignored (item already registered)."""
        import fuo_personal_radio
        fuo_personal_radio.enable(mock_app)
        call_count = mock_app.mymusic_uimgr.add_item.call_count
        fuo_personal_radio.enable(mock_app)
        assert mock_app.mymusic_uimgr.add_item.call_count == call_count

    def test_disable_noop_when_not_enabled(self, mock_app):
        """disable without prior enable does nothing."""
        import fuo_personal_radio
        fuo_personal_radio.disable(mock_app)
        mock_app.mymusic_uimgr.clear.assert_not_called()

    def test_enable_disable_cycle(self, mock_app):
        """enable -> disable clears items."""
        import fuo_personal_radio
        fuo_personal_radio.enable(mock_app)
        fuo_personal_radio.disable(mock_app)
        mock_app.mymusic_uimgr.clear.assert_called_once()

    def test_enable_disable_enable(self, mock_app):
        """Re-enable after disable works."""
        import fuo_personal_radio
        fuo_personal_radio.enable(mock_app)
        fuo_personal_radio.disable(mock_app)
        mock_app.mymusic_uimgr.add_item.reset_mock()
        fuo_personal_radio.enable(mock_app)
        mock_app.mymusic_uimgr.add_item.assert_called_once()

    def test_enable_sets_global_enabled_flag(self, mock_app):
        import fuo_personal_radio
        assert fuo_personal_radio._enabled is False
        fuo_personal_radio.enable(mock_app)
        assert fuo_personal_radio._enabled is True
        fuo_personal_radio.disable(mock_app)
        assert fuo_personal_radio._enabled is False

    def test_enable_shows_my_music_con(self, mock_app):
        """enable() must show the MyMusic sidebar container (hidden by default)."""
        import fuo_personal_radio
        fuo_personal_radio.enable(mock_app)
        mock_app.ui.left_panel.my_music_con.show.assert_called_once()

    def test_disable_hides_my_music_con(self, mock_app):
        """disable() must hide the MyMusic sidebar container."""
        import fuo_personal_radio
        fuo_personal_radio.enable(mock_app)
        fuo_personal_radio.disable(mock_app)
        mock_app.ui.left_panel.my_music_con.hide.assert_called_once()

    def test_remove_live_lyric_aio_receiver_for_shutdown(self, mock_app):
        import fuo_personal_radio

        class _SignalPublisher:
            def publish(self, name, *args):
                return name, args

        publisher = _SignalPublisher()
        receiver = functools.partial(
            publisher.publish, "live_lyric.sentence_changed"
        )
        signal = MagicMock()
        signal.receivers = {receiver}
        signal.aioqueued_receiver_ids = {id(receiver)}
        mock_app.live_lyric = MagicMock()
        mock_app.live_lyric.sentence_changed = signal

        removed = fuo_personal_radio._remove_live_lyric_aio_receivers(mock_app)

        assert removed == 1
        assert receiver not in signal.receivers
        assert id(receiver) not in signal.aioqueued_receiver_ids


# ---------------------------------------------------------------------------
# TestRadioShowPipeline — standalone function checks
# ---------------------------------------------------------------------------

class TestRadioShowPipeline:
    """Test the _radio_show pipeline entry points."""

    @pytest.fixture(autouse=True)
    def _setup(self):
        mock = _mock_feeluown_imports()
        sys.modules["feeluown"] = mock
        sys.modules["feeluown.gui"] = mock.gui
        sys.modules["feeluown.gui.uimodels"] = mock.gui.uimodels
        sys.modules["feeluown.gui.uimodels.my_music"] = (
            mock.gui.uimodels.my_music
        )
        sys.modules["feeluown.gui.widgets"] = mock.gui.widgets
        sys.modules["feeluown.i18n"] = mock.i18n
        sys.modules["feeluown.library"] = mock.library
        sys.modules["feeluown.library.models"] = mock.library.models
        sys.modules["feeluown.library.excs"] = mock.library.excs
        sys.modules["feeluown.media"] = mock.media
        yield
        for mod in list(sys.modules):
            if mod.startswith("feeluown") or mod == "fuo_personal_radio":
                del sys.modules[mod]

    def test_radio_morning_is_callable(self):
        import fuo_personal_radio
        assert callable(fuo_personal_radio.radio_morning)

    def test_radio_vibe_is_callable(self):
        import fuo_personal_radio
        assert callable(fuo_personal_radio.radio_vibe)

    def test_radio_show_function_exists(self):
        import fuo_personal_radio
        assert callable(fuo_personal_radio._radio_show)

    def test_radio_morning_is_async(self):
        import fuo_personal_radio
        import inspect
        assert inspect.iscoroutinefunction(fuo_personal_radio.radio_morning)

    def test_radio_vibe_is_async(self):
        import fuo_personal_radio
        import inspect
        assert inspect.iscoroutinefunction(fuo_personal_radio.radio_vibe)

    def test_radio_show_is_async(self):
        import fuo_personal_radio
        import inspect
        assert inspect.iscoroutinefunction(fuo_personal_radio._radio_show)
