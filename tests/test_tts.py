"""Tests for tts.py."""
import base64
import pytest
from unittest.mock import patch, MagicMock, ANY
from personal_radio.tts import synthesize, synthesize_to_file, TTSError
from personal_radio.config import TTSOptions


class TestSynthesizeV1:
    def test_empty_text_raises(self):
        with pytest.raises(ValueError):
            synthesize("", "id", "tok")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValueError):
            synthesize("   ", "id", "tok")

    @patch("personal_radio.tts.requests")
    def test_happy_path(self, mock_req):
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


class TestSynthesizeV3:
    @patch("personal_radio.tts.requests")
    def test_v3_happy_path(self, mock_req):
        fake_audio = b"v3_audio_data"
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(fake_audio).decode(),
        }
        mock_req.post.return_value = mock_resp
        result = synthesize("你好", "id", "tok", resource_id="seed-tts-2.0")
        assert result == fake_audio

    @patch("personal_radio.tts.requests")
    def test_v3_uses_correct_headers(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(b"x").decode(),
        }
        mock_req.post.return_value = mock_resp
        synthesize("hello", "id", "api-key-123", resource_id="seed-tts-2.0")
        call_headers = mock_req.post.call_args[1]["headers"]
        assert call_headers["X-Api-Key"] == "api-key-123"
        assert call_headers["X-Api-Resource-Id"] == "seed-tts-2.0"

    @patch("personal_radio.tts.requests")
    def test_v3_passes_emotion_params(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(b"x").decode(),
        }
        mock_req.post.return_value = mock_resp
        opts = TTSOptions(emotion="happy", emotion_scale=4, speech_rate=5)
        synthesize("hello", "id", "key", resource_id="seed-tts-2.0", options=opts)
        call_body = mock_req.post.call_args[1]["json"]
        assert call_body["req_params"]["audio_params"]["emotion"] == "happy"
        assert call_body["req_params"]["audio_params"]["emotion_scale"] == 4

    @patch("personal_radio.tts.requests")
    def test_v3_no_emotion_when_none(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(b"x").decode(),
        }
        mock_req.post.return_value = mock_resp
        synthesize("hello", "id", "key", resource_id="seed-tts-2.0")
        call_body = mock_req.post.call_args[1]["json"]
        assert "emotion" not in call_body["req_params"]["audio_params"]

    @patch("personal_radio.tts.requests")
    def test_v3_uses_speaker_from_voice_type(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "code": 3000,
            "data": base64.b64encode(b"x").decode(),
        }
        mock_req.post.return_value = mock_resp
        synthesize("hi", "id", "key", voice_type="BV701_streaming", resource_id="seed-tts-2.0")
        call_body = mock_req.post.call_args[1]["json"]
        assert call_body["req_params"]["speaker"] == "BV701_streaming"

    @patch("personal_radio.tts.requests")
    def test_v3_http_error(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = False
        mock_resp.status_code = 401
        mock_resp.text = "unauthorized"
        mock_req.post.return_value = mock_resp
        with pytest.raises(TTSError):
            synthesize("x", "id", "key", resource_id="seed-tts-2.0")

    @patch("personal_radio.tts.requests")
    def test_v3_bad_code(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {"code": 3001, "message": "invalid"}
        mock_req.post.return_value = mock_resp
        with pytest.raises(TTSError):
            synthesize("x", "id", "key", resource_id="seed-tts-2.0")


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
