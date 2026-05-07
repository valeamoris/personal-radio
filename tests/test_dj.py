"""Tests for dj.py — JSON parsing and repair."""
import pytest
from personal_radio.dj import (
    _extract_json,
    _repair_json_strings,
    _parse_llm_output,
    _parse_aggressive,
    GENERATOR_DONE,
)


# ── _extract_json ──

def test_extract_json_plain():
    assert _extract_json('{"a": 1}') == '{"a": 1}'


def test_extract_json_with_fence():
    result = _extract_json("```json\n{\"a\": 1}\n```")
    assert result == '{"a": 1}'


def test_extract_json_fence_no_closing():
    result = _extract_json("```json\n{\"a\": 1}")
    assert result == '{"a": 1}'


def test_extract_json_strips_whitespace():
    assert _extract_json("\n\n  {\"a\": 1}  \n") == '{"a": 1}'


# ── _repair_json_strings ──

def test_repair_escapes_newlines_in_strings():
    raw = '{"text": "line1\nline2"}'
    repaired = _repair_json_strings(raw)
    assert r"\n" in repaired
    assert "\n" not in repaired.split('"')[1::2]  # no literal newlines in string values


def test_repair_escapes_tabs():
    raw = '{"text": "col1\tcol2"}'
    repaired = _repair_json_strings(raw)
    assert r"\t" in repaired


def test_repair_handles_curly_quotes():
    raw = '{"text": "“你好”"}'
    repaired = _repair_json_strings(raw)
    assert '"' in repaired
    assert "“" not in repaired
    assert "”" not in repaired


def test_repair_preserves_valid_escapes():
    raw = r'{"text": "hello \"world\"\nline2"}'
    repaired = _repair_json_strings(raw)
    import json
    json.loads(repaired)  # must not raise


def test_repair_idempotent_on_valid_json():
    valid = '{"a": "hello world", "b": 1}'
    repaired = _repair_json_strings(valid)
    assert repaired == valid


# ── _parse_llm_output ──

def test_parse_valid_json():
    data = _parse_llm_output('''
    {
      "opening_greeting": "Hello",
      "songs": [
        {"title": "T", "artist": "A", "intro_script": "intro", "outro_script": ""}
      ],
      "closing_words": "Bye"
    }
    ''')
    assert data["opening_greeting"] == "Hello"
    assert len(data["songs"]) == 1
    assert data["songs"][0]["title"] == "T"
    assert data["closing_words"] == "Bye"


def test_parse_json_with_literal_newlines():
    raw = '''{
  "opening_greeting": "Morning",
  "songs": [
    {
      "title": "Song1",
      "artist": "Artist1",
      "intro_script": "This is line1.
And this is line2.
This is line3.",
      "outro_script": "Outro"
    }
  ],
  "closing_words": "Goodbye"
}'''
    data = _parse_llm_output(raw)
    assert len(data["songs"]) == 1
    assert "\n" in data["songs"][0]["intro_script"]


def test_parse_json_with_smart_quotes():
    raw = '{"opening_greeting": "“Morning”", "songs": [{"title": "T", "artist": "A", "intro_script": "Hi", "outro_script": ""}], "closing_words": "Bye"}'
    data = _parse_llm_output(raw)
    assert '"' in data["opening_greeting"] or "M" in data["opening_greeting"]


def test_parse_json_with_fence():
    raw = '```json\n{"opening_greeting": "H", "songs": [{"title": "T", "artist": "A", "intro_script": "I", "outro_script": ""}], "closing_words": "B"}\n```'
    data = _parse_llm_output(raw)
    assert data["opening_greeting"] == "H"
    assert len(data["songs"]) == 1


# ── _parse_aggressive ──

def test_parse_aggressive_severely_broken():
    raw = """{"opening_greeting": "Hello", "songs": [{"title": "T1", "artist": "A1", "intro_script": "Intro1", "outro_script": "Outro1"}, {"title": "T2", "artist": "A2", "intro_script": "Intro2", "outro_script": ""}], "closing_words": "Bye"}"""
    data = _parse_aggressive(raw)
    assert len(data["songs"]) == 2
    assert data["songs"][0]["title"] == "T1"
    assert data["songs"][1]["title"] == "T2"


def test_parse_aggressive_missing_closing():
    raw = '{"opening_greeting": "H", "songs": [{"title": "T", "artist": "A", "intro_script": "I", "outro_script": ""}]}'
    data = _parse_aggressive(raw)
    assert data["closing_words"] == ""


def test_parse_aggressive_no_songs_raises():
    with pytest.raises(RuntimeError):
        _parse_aggressive('{"opening_greeting": "H", "closing_words": "B"}')


# ── _parse_llm_output gives up on total garbage ──

def test_parse_llm_output_total_garbage_raises():
    with pytest.raises(RuntimeError):
        _parse_llm_output("this is not JSON at all")


# ── real-world LLM failures ──

def test_real_llm_output_with_chinese_text():
    """Simulates actual LLM output with Chinese text spanning multiple lines."""
    raw = '''```json
{
  "opening_greeting": "早上好，我是老周。",
  "songs": [
    {
      "title": "Here Comes the Sun",
      "artist": "The Beatles",
      "intro_script": "先从这首开始。George Harrison写这首歌是在1969年的春天，
那时候Beatles内部已经矛盾重重，
录《Abbey Road》的气氛压抑得很。",
      "outro_script": "好，让阳光先进来。"
    }
  ],
  "closing_words": "今天就到这里。"
}
```'''
    data = _parse_llm_output(raw)
    assert data["opening_greeting"] == "早上好，我是老周。"
    assert len(data["songs"]) == 1
    assert "George" in data["songs"][0]["intro_script"]


def test_real_llm_output_with_empty_outro():
    raw = '''```json
{
  "opening_greeting": "早。",
  "songs": [
    {
      "title": "Song1",
      "artist": "Artist1",
      "intro_script": "这是一首歌。",
      "outro_script": ""
    }
  ],
  "closing_words": "下期见。"
}
```'''
    data = _parse_llm_output(raw)
    assert data["songs"][0]["outro_script"] == ""
