"""Tests for dj.py — JSON parsing, repair, script generation."""
import pytest
from unittest.mock import patch, MagicMock
from personal_radio.dj import (
    _extract_json, _repair_json_strings, _parse_llm_output,
    _parse_aggressive, _build_system_prompt, generate_script_streaming,
    GENERATOR_DONE,
)


class TestExtractJson:
    def test_plain_json(self):
        assert _extract_json('{"a": 1}') == '{"a": 1}'

    def test_with_fence(self):
        r = _extract_json('```json\n{"a": 1}\n```')
        assert r == '{"a": 1}'

    def test_fence_no_closing(self):
        r = _extract_json('```json\n{"a": 1}')
        assert r == '{"a": 1}'

    def test_strips_whitespace(self):
        assert _extract_json('\n\n  {"a": 1}  \n') == '{"a": 1}'


class TestRepairJsonStrings:
    def test_escapes_newlines(self):
        raw = '{"text": "line1\nline2"}'
        repaired = _repair_json_strings(raw)
        import json
        json.loads(repaired)

    def test_escapes_tabs(self):
        repaired = _repair_json_strings('{"text": "col1\tcol2"}')
        assert r"\t" in repaired

    def test_curly_quotes_as_json_delimiters_normalized(self):
        """Curly quotes used AS JSON delimiters (outside strings) get straightened."""
        repaired = _repair_json_strings('“opening_greeting”: “hello”')
        assert "“" not in repaired
        assert "”" not in repaired
        assert '"' in repaired

    def test_curly_quotes_inside_string_survive(self):
        """Curly quotes inside a JSON string value are content, not delimiters."""
        repaired = _repair_json_strings('{"text": "“你好”"}')
        assert "“" in repaired
        assert "”" in repaired
        import json
        d = json.loads(repaired)
        assert "“" in d["text"]

    def test_preserves_valid_escapes(self):
        import json
        json.loads(_repair_json_strings(r'{"text": "hello \"world\"\nline2"}'))

    def test_curly_quotes_inside_string_value(self):
        """Chinese curly quotes inside a JSON string value must survive as-is.
        They are NOT JSON delimiters — they're part of the content."""
        raw = '{"intro_script": "法国人叫她“小云雀”"}'
        repaired = _repair_json_strings(raw)
        import json
        d = json.loads(repaired)
        assert "小云雀" in d["intro_script"]

    def test_idempotent_on_valid(self):
        valid = '{"a": "hello", "b": 1}'
        assert _repair_json_strings(valid) == valid


class TestParseLlmOutput:
    def test_valid_json(self):
        d = _parse_llm_output('{"opening_greeting":"H","songs":[{"title":"T","artist":"A","intro_script":"i","outro_script":""}],"closing_words":"B"}')
        assert d["opening_greeting"] == "H"
        assert len(d["songs"]) == 1

    def test_literal_newlines(self):
        d = _parse_llm_output('''{
  "opening_greeting": "M",
  "songs": [{"title": "S","artist": "A","intro_script": "Line1.\nLine2.","outro_script": ""}],
  "closing_words": "G"
}''')
        assert len(d["songs"]) == 1

    def test_with_fence(self):
        d = _parse_llm_output('```json\n{"opening_greeting":"H","songs":[{"title":"T","artist":"A","intro_script":"I","outro_script":""}],"closing_words":"B"}\n```')
        assert d["opening_greeting"] == "H"

    def test_total_garbage_raises(self):
        with pytest.raises(RuntimeError):
            _parse_llm_output("not json at all")

    def test_real_chinese_output(self):
        raw = '''```json
{
  "opening_greeting": "早上好，我是老周。",
  "songs": [
    {"title": "Here Comes the Sun","artist": "The Beatles","intro_script": "George Harrison写这首歌是在1969年的春天。\n那时候Beatles内部已经矛盾重重。","outro_script": "好。"}
  ],
  "closing_words": "下期见。"
}
```'''
        d = _parse_llm_output(raw)
        assert d["opening_greeting"] == "早上好，我是老周。"
        assert len(d["songs"]) == 1

    def test_empty_outro(self):
        d = _parse_llm_output('{"opening_greeting":"H","songs":[{"title":"T","artist":"A","intro_script":"I","outro_script":""}],"closing_words":"B"}')
        assert d["songs"][0]["outro_script"] == ""


class TestParseAggressive:
    def test_two_songs(self):
        data = _parse_aggressive('{"opening_greeting":"H","songs":[{"title":"T1","artist":"A1","intro_script":"I1","outro_script":"O1"},{"title":"T2","artist":"A2","intro_script":"I2","outro_script":""}],"closing_words":"B"}')
        assert len(data["songs"]) == 2
        assert data["songs"][0]["title"] == "T1"

    def test_missing_closing_defaults_empty(self):
        data = _parse_aggressive('{"opening_greeting":"H","songs":[{"title":"T","artist":"A","intro_script":"I","outro_script":""}]}')
        assert data["closing_words"] == ""

    def test_no_songs_raises(self):
        with pytest.raises(RuntimeError):
            _parse_aggressive('{"not_songs":"nope"}')


class TestBuildSystemPrompt:
    @pytest.fixture
    def config(self):
        from personal_radio.config import AppConfig
        return AppConfig.model_validate({
            "qqmusic": {"cookie": "x"},
            "openrouter": {"api_key": "x"},
            "tts": {"app_id": "x", "access_token": "x"},
        })

    def test_includes_dj_name(self, config):
        prompt = _build_system_prompt(config, {}, [])
        assert "老周" in prompt

    def test_includes_time_of_day(self, config):
        prompt = _build_system_prompt(config, {}, [])
        assert any(t in prompt for t in ("清晨", "上午", "下午", "傍晚", "深夜", "中午"))

    def test_includes_favorites(self, config):
        prompt = _build_system_prompt(config, {"favorite_artists": "周杰伦"}, [])
        assert "周杰伦" in prompt

    def test_includes_banned(self, config):
        prompt = _build_system_prompt(config, {"banned_artists": "某歌手"}, [])
        assert "某歌手" in prompt

    def test_includes_recent_listens(self, config):
        prompt = _build_system_prompt(config, {}, [
            {"artist": "Artist1", "song_title": "Song1", "action": "played"}
        ])
        assert "Artist1" in prompt

    def test_includes_vibe(self, config):
        prompt = _build_system_prompt(config, {}, [], vibe="今天心情不好")
        assert "今天心情不好" in prompt

    def test_includes_emotion_guidance(self, config):
        prompt = _build_system_prompt(config, {}, [])
        assert "emotion" in prompt.lower()


class TestGenerateScriptStreaming:
    @pytest.fixture
    def config(self):
        from personal_radio.config import AppConfig
        return AppConfig.model_validate({
            "qqmusic": {"cookie": "x"},
            "openrouter": {"api_key": "test-key"},
            "tts": {"app_id": "x", "access_token": "x"},
        })

    def test_streams_then_returns_dict(self, config):
        mc = MagicMock()
        mc.chat.completions.create.return_value = iter([
            MagicMock(choices=[MagicMock(delta=MagicMock(content='{"opening_greeting":"H","songs":[{"title":"T","artist":"A","intro_script":"I","outro_script":""}],"closing_words":"B"}'))]),
        ])
        gen = generate_script_streaming(config, {}, [], client=mc)
        chunks = list(gen)
        # Last non-sentinel chunk should be GENERATOR_DONE
        done_idx = chunks.index(GENERATOR_DONE)
        assert done_idx == 1  # after text chunk
        # After GENERATOR_DONE comes the dict
        result = chunks[done_idx + 1]
        assert isinstance(result, dict)
        assert result["opening_greeting"] == "H"

    def test_openrouter_base_url(self, config):
        from personal_radio.dj import _build_client
        client = _build_client(config)
        assert "openrouter.ai" in str(client.base_url)
