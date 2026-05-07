"""Tests for tts.py."""
import pytest
from unittest.mock import patch, MagicMock
from personal_radio.tts import synthesize, synthesize_to_file, TTSError


class TestSynthesize:
    def test_empty_text_raises(self):
        with pytest.raises(ValueError):
            synthesize("", "id", "tok")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValueError):
            synthesize("   ", "id", "tok")

    @patch("personal_radio.tts.requests")
    def test_happy_path(self, mock_req):
        import base64
        fake_audio = b"fake_mp3_data"
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(fake_audio).decode(),
        }
        mock_req.post.return_value = mock_resp
        result = synthesize("你好", "id", "tok")
        assert result == fake_audio

    @patch("personal_radio.tts.requests")
    def test_api_error_code(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {"code": 3001, "message": "bad"}
        mock_req.post.return_value = mock_resp
        with pytest.raises(TTSError):
            synthesize("hello", "id", "tok")

    @patch("personal_radio.tts.requests")
    def test_http_error(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = False
        mock_resp.status_code = 500
        mock_resp.text = "error"
        mock_req.post.return_value = mock_resp
        with pytest.raises(TTSError):
            synthesize("hello", "id", "tok")

    @patch("personal_radio.tts.requests")
    def test_missing_audio_data(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {"code": 3000}
        mock_req.post.return_value = mock_resp
        with pytest.raises(TTSError):
            synthesize("hello", "id", "tok")


class TestSynthesizeToFile:
    @patch("personal_radio.tts.requests")
    def test_creates_file(self, mock_req, tmp_path):
        import base64, personal_radio.tts as tts_mod
        tts_mod.TEMP_DIR = tmp_path
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(b"mp3_data").decode(),
        }
        mock_req.post.return_value = mock_resp
        path = synthesize_to_file("你好", "id", "tok")
        assert path.exists()
        assert path.read_bytes() == b"mp3_data"

    @patch("personal_radio.tts.requests")
    def test_cache_hit_skips_api(self, mock_req, tmp_path):
        import base64, personal_radio.tts as tts_mod
        tts_mod.TEMP_DIR = tmp_path
        # First call creates the file
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(b"first_call").decode(),
        }
        mock_req.post.return_value = mock_resp
        path1 = synthesize_to_file("相同文本", "id", "tok")
        assert path1.read_bytes() == b"first_call"

        # Second call with same text — should hit cache, avoid API
        mock_req.post.reset_mock()
        path2 = synthesize_to_file("相同文本", "id", "tok")
        assert path2 == path1
        mock_req.post.assert_not_called()
