"""Tests for mixer.py — FFmpeg pre-mix of TTS + song intro."""
import os
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock, ANY


class TestPreMixTtsAndSong:
    def test_ffmpeg_not_found(self, mocker):
        """If ffmpeg isn't installed, raise clear error."""
        mocker.patch("shutil.which", return_value=None)
        from personal_radio.mixer import pre_mix_tts_and_song, FFmpegNotFound
        with pytest.raises(FFmpegNotFound):
            pre_mix_tts_and_song(Path("/tmp/tts.mp3"), "http://song")

    @patch("subprocess.run")
    def test_calls_ffmpeg_download_intro(self, mock_run, mocker):
        """First ffmpeg call downloads song intro."""
        mocker.patch("shutil.which", return_value="/opt/homebrew/bin/ffmpeg")
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        from personal_radio.mixer import pre_mix_tts_and_song
        pre_mix_tts_and_song(Path("/tmp/tts.mp3"), "http://song", intro_duration=20)

        # First call: download song intro
        download_call = mock_run.call_args_list[0]
        args = download_call[0][0]
        assert "http://song" in args or any("http://song" in str(a) for a in args)

    @patch("subprocess.run")
    def test_calls_ffmpeg_mix(self, mock_run, mocker):
        """Final ffmpeg call mixes TTS + low-volume intro."""
        mocker.patch("shutil.which", return_value="/opt/homebrew/bin/ffmpeg")
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        from personal_radio.mixer import pre_mix_tts_and_song
        pre_mix_tts_and_song(Path("/tmp/tts.mp3"), "http://song")

        # Find the amix call (which has filter_complex)
        mix_calls = [c for c in mock_run.call_args_list if "amix" in " ".join(str(a) for a in c[0][0])]
        assert len(mix_calls) >= 1, "Should have an amix call"

    @patch("subprocess.run")
    def test_returns_output_path(self, mock_run, mocker):
        """Returns path to the mixed output file."""
        mocker.patch("shutil.which", return_value="/opt/homebrew/bin/ffmpeg")
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        from personal_radio.mixer import pre_mix_tts_and_song
        result = pre_mix_tts_and_song(Path("/tmp/tts.mp3"), "http://song")
        assert result.suffix == ".mp3"

    @patch("subprocess.run")
    def test_raises_on_ffmpeg_failure(self, mock_run, mocker):
        """If FFmpeg fails, raise MixerError."""
        mocker.patch("shutil.which", return_value="/opt/homebrew/bin/ffmpeg")
        mock_result = MagicMock()
        mock_result.returncode = 1
        mock_result.stderr = b"Connection refused"
        mock_run.return_value = mock_result

        from personal_radio.mixer import pre_mix_tts_and_song, MixerError
        with pytest.raises(MixerError):
            pre_mix_tts_and_song(Path("/tmp/tts.mp3"), "http://song")

    @patch("subprocess.run")
    def test_uses_bed_volume(self, mock_run, mocker):
        """Bed volume parameter is reflected in ffmpeg args."""
        mocker.patch("shutil.which", return_value="/opt/homebrew/bin/ffmpeg")
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        from personal_radio.mixer import pre_mix_tts_and_song
        pre_mix_tts_and_song(Path("/tmp/tts.mp3"), "http://song", bed_volume=0.15)

        # Find the volume adjustment call
        vol_calls = [c for c in mock_run.call_args_list if "volume=0.15" in " ".join(str(a) for a in c[0][0])]
        assert len(vol_calls) >= 1
