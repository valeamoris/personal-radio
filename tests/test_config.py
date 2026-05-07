"""Tests for config.py."""
import pytest
import structlog
from personal_radio.config import AppConfig, QQMusicConfig, OpenRouterConfig, TTSConfig, DJConfig, DJShowConfig


class TestQQMusicConfig:
    def test_minimal(self):
        c = QQMusicConfig(cookie="test")
        assert c.cookie == "test"


class TestOpenRouterConfig:
    def test_minimal(self):
        c = OpenRouterConfig(api_key="sk-test")
        assert c.api_key == "sk-test"

    def test_default_model(self):
        c = OpenRouterConfig(api_key="k")
        assert c.model == "anthropic/claude-sonnet-4"


class TestTTSConfig:
    def test_defaults(self):
        c = TTSConfig(app_id="a", access_token="t")
        assert c.voice_type == "BV701_streaming"
        assert c.base_url == "https://openspeech.bytedance.com/api/v1/tts"


class TestDJConfig:
    def test_defaults(self):
        c = DJConfig()
        assert c.name == "老周"
        assert c.show.songs_per_show == 7
        assert c.show.intro_max_chars == 200
        assert c.show.outro_max_chars == 100
        assert c.show.language == "zh-CN"


class TestAppConfig:
    def test_validates_minimal(self):
        data = {
            "qqmusic": {"cookie": "test_cookie"},
            "openrouter": {"api_key": "test_key"},
            "tts": {"app_id": "test_id", "access_token": "test_token"},
        }
        config = AppConfig.model_validate(data)
        assert config.qqmusic.cookie == "test_cookie"
        assert config.openrouter.model == "anthropic/claude-sonnet-4"
        assert config.tts.voice_type == "BV701_streaming"
        assert config.dj.name == "老周"
        assert config.dj.show.songs_per_show == 7

    def test_missing_required_field_raises(self):
        with pytest.raises(Exception):
            AppConfig.model_validate({"qqmusic": {"cookie": "c"}})

    def test_custom_dj_name(self):
        data = {
            "qqmusic": {"cookie": "c"},
            "openrouter": {"api_key": "k"},
            "tts": {"app_id": "a", "access_token": "t"},
            "dj": {"name": "小王", "show": {"songs_per_show": 5}},
        }
        config = AppConfig.model_validate(data)
        assert config.dj.name == "小王"
        assert config.dj.show.songs_per_show == 5
