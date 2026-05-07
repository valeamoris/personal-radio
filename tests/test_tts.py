"""Tests for tts.py."""
import pytest
from personal_radio.tts import synthesize, synthesize_to_file, TTSError


def test_synthesize_empty_text_raises():
    with pytest.raises(ValueError):
        synthesize("", "fake_id", "fake_token")


def test_synthesize_whitespace_only_raises():
    with pytest.raises(ValueError):
        synthesize("   ", "fake_id", "fake_token")
