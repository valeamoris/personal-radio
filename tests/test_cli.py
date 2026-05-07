"""Tests for cli.py — resume stage is split into LLM / search / playURL / play."""
import pytest
from unittest.mock import patch, MagicMock, call
from personal_radio.cli import app
from typer.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def mock_config(monkeypatch):
    from personal_radio.config import AppConfig
    config = AppConfig.model_validate({
        "qqmusic": {"cookie": "test_cookie"},
        "openrouter": {"api_key": "sk-test"},
        "tts": {"app_id": "app", "access_token": "tok"},
    })
    monkeypatch.setattr("personal_radio.cli.AppConfig.load", lambda: config)
    return config


# ── cookie-refresh ──

def test_cookie_refresh_prints_instructions(runner):
    result = runner.invoke(app, ["cookie-refresh"])
    assert result.exit_code == 0
    assert "Cookie" in result.stdout


# ── status ──

def test_status_no_history(runner, monkeypatch):
    monkeypatch.setattr("personal_radio.cli.init_db", lambda: None)
    monkeypatch.setattr("personal_radio.cli.get_conn", MagicMock)
    monkeypatch.setattr("personal_radio.cli.get_recent_listens", lambda conn, limit: [])
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert "收听记录" in result.stdout


def test_status_with_history(runner, monkeypatch):
    monkeypatch.setattr("personal_radio.cli.init_db", lambda: None)
    conn_mock = MagicMock()
    monkeypatch.setattr("personal_radio.cli.get_conn", lambda: conn_mock)
    monkeypatch.setattr("personal_radio.cli.get_recent_listens",
        lambda conn, limit: [{"song_title": "Yesterday", "artist": "Beatles", "played_at": "2026-05-07 10:00"}])
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert "Yesterday" in result.stdout
