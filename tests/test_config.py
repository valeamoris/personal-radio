"""Tests for config.py."""
import pytest
from personal_radio.config import AppConfig


def test_app_config_validates_minimal():
    """Minimal valid config should parse."""
    data = {
        "qqmusic": {"cookie": "test_cookie"},
        "openrouter": {"api_key": "test_key"},
        "tts": {"app_id": "test_id", "access_token": "test_token"},
    }
    config = AppConfig.model_validate(data)
    assert config.qqmusic.cookie == "test_cookie"
    assert config.openrouter.model == "anthropic/claude-sonnet-4"  # default
    assert config.tts.voice_type == "BV701_streaming"  # default
    assert config.dj.name == "老周"  # default
    assert config.dj.show.songs_per_show == 7


def test_app_config_dj_defaults():
    data = {
        "qqmusic": {"cookie": "c"},
        "openrouter": {"api_key": "k"},
        "tts": {"app_id": "a", "access_token": "t"},
    }
    config = AppConfig.model_validate(data)
    assert config.dj.show.intro_max_chars == 200
    assert config.dj.show.outro_max_chars == 100
    assert config.dj.show.language == "zh-CN"
