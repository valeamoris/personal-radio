"""DJ brain — OpenRouter LLM with streaming output."""
import json
import logging
import re
from datetime import datetime

import structlog
from openai import OpenAI

from personal_radio.config import AppConfig

logger = structlog.get_logger()


DJ_SYSTEM_PROMPT = """你是一个资深的音乐爱好者，听了二十多年音乐。你的名字叫{name}。
你温暖、博学但不卖弄，推荐音乐时带着真诚的热情。
你对各种流派都有涉猎——从古典到爵士、从摇滚到电子、从民谣到嘻哈。
你能随口说出每首歌背后的故事：录音花絮、乐手八卦、创作背景、文化影响。
你有一种自然的说话方式——像一个老朋友在聊天，不是播报员在念稿。
你的品味是经过时间打磨的，你有自己的音乐立场，不会推荐你觉得不好的歌。

## 节目规则
- 你在主持一档电台节目，时长约30分钟
- 推荐 {songs_per_show} 首歌，每首歌之间说一段intro（不超过 {intro_max_chars} 字）
- 每首歌之后说一段outro（简短过渡，不超过 {outro_max_chars} 字）
- 开场问候要温暖自然，提到现在是{time_of_day}
- 结尾要简短温馨
- 如果你知道听众的喜好和最近的收听记录，自然地引用它们。不要刻意、不要过度

## 重要提醒
- 推荐真实存在的好音乐——你在推荐给你最好的朋友听
- 歌曲选择考虑到当前时间、听众的品味和最近听过的内容
- intro_script 是你在说话，不是稿件——自然、有温度、有自己的见解
- 如果不知道某首歌的背景故事，就说说它给你的感觉或为什么推荐它
- 用中文说话，但歌名和歌手名保持原文

## TTS 情感控制
你的台词会通过语音合成朗读给听众。为了让声音更有感情，为每段台词附加情感标签。
可用情感值: happy(开心), sad(悲伤), storytelling(娓娓道来), narrator(旁白叙述), pleased(愉悦), comfort(安慰鼓励)
情感强度 emotion_scale: 1(轻微) - 5(强烈), 0 或省略表示自动
context_text 用于自然语言描述想要的声音效果（可选，如"用温暖亲切的语气说话，像个老朋友"），可为空

## 输出格式
你必须只输出以下 JSON 格式，不要任何其他文字：
{{
  "opening_greeting": "开场问候",
  "opening_emotion": "开场情感标签",
  "opening_emotion_scale": 3,
  "opening_context_text": "用温暖自然的语气问候，像个老朋友一样",
  "songs": [
    {{
      "title": "歌名",
      "artist": "歌手名",
      "intro_script": "介绍这首歌的话语，不超过{intro_max_chars}字",
      "intro_emotion": "介绍时的情感标签",
      "intro_emotion_scale": 3,
      "intro_context_text": "用娓娓道来的方式讲述这首歌背后的故事",
      "outro_script": "简短过渡语，不超过{outro_max_chars}字（可为空字符串）"
    }}
  ],
  "closing_words": "结束语"
}}"""


def _build_system_prompt(config: AppConfig, profile: dict, recent_listens: list[dict], vibe: str = "") -> str:
    """Build the DJ system prompt with injected context."""
    now = datetime.now()
    hour = now.hour
    if hour < 8:
        time_of_day = "清晨"
    elif hour < 12:
        time_of_day = "上午"
    elif hour < 14:
        time_of_day = "中午"
    elif hour < 18:
        time_of_day = "下午"
    elif hour < 21:
        time_of_day = "傍晚"
    else:
        time_of_day = "深夜"

    prompt = DJ_SYSTEM_PROMPT.format(
        name=config.dj.name,
        songs_per_show=config.dj.show.songs_per_show,
        intro_max_chars=config.dj.show.intro_max_chars,
        outro_max_chars=config.dj.show.outro_max_chars,
        time_of_day=time_of_day,
    )

    context_parts = []
    if profile:
        favorites = profile.get("favorite_artists", "")
        if favorites:
            context_parts.append(f"听众喜欢的艺人: {favorites}")
        banned = profile.get("banned_artists", "")
        if banned:
            context_parts.append(f"听众不喜欢的艺人（避免推荐）: {banned}")

    if recent_listens:
        lines = ["最近听过的歌曲:"]
        for r in recent_listens[:20]:
            lines.append(f"  - {r['artist']} - {r['song_title']} ({r['action']})")
        context_parts.append("\n".join(lines))

    if vibe:
        context_parts.append(f"听众今天的状态/心情: {vibe}")

    if context_parts:
        prompt += "\n\n## 当前听众信息\n" + "\n".join(context_parts)

    return prompt


def _build_client(config: AppConfig) -> OpenAI:
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=config.openrouter.api_key,
        default_headers={
            "HTTP-Referer": "https://github.com/personal-radio",
            "X-Title": "Personal Radio",
        },
    )


def _extract_json(text: str) -> str:
    """Strip ```json fences if present."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[-1].strip() == "```":
            text = "\n".join(lines[1:-1])
        else:
            text = "\n".join(lines[1:])
    return text.strip()


def _repair_json_strings(text: str) -> str:
    """Fix JSON failures in LLM output."""
    # Normalize single quotes to straight (always — they aren’t valid JSON delimiters)
    text = text.replace("‘", "'").replace("’", "'")
    text = text.replace("＂", '"')   # fullwidth quotation mark

    _DELIMITER_AFTER = frozenset((":", ",", "]", "}"))

    result = []
    in_string = False
    escape_next = False
    for i, ch in enumerate(text):
        if escape_next:
            result.append(ch)
            escape_next = False
            continue
        if ch == "\\" and not escape_next:
            result.append(ch)
            escape_next = True
            continue
        if in_string:
            if ch == "\n":
                result.append("\\n")
            elif ch == "\r":
                result.append("\\r")
            elif ch == "\t":
                result.append("\\t")
            elif ch == '"':
                # A " inside a string is either the closing delimiter
                # or unescaped content. Look at the next non-whitespace char.
                j = i + 1
                while j < len(text) and text[j] in (" ", "\t", "\n", "\r"):
                    j += 1
                nxt = text[j] if j < len(text) else ""
                if nxt in _DELIMITER_AFTER:
                    # Closing delimiter — end the string
                    in_string = False
                    result.append(ch)
                else:
                    # Content quote — escape it
                    result.append("\\\"")
            else:
                result.append(ch)
        else:
            if ch == "“":
                result.append('"')
            elif ch == "”":
                result.append('"')
            elif ch == '"':
                in_string = True
                result.append(ch)
            else:
                result.append(ch)
    return "".join(result)


def _parse_llm_output(raw_text: str) -> dict:
    """Parse LLM JSON output, using increasingly aggressive repair."""
    json_str = _extract_json(raw_text)

    strategies = [
        lambda s: json.loads(s),
        lambda s: json.loads(_repair_json_strings(s)),
        _parse_aggressive,
    ]
    last_exc = None
    for strategy in strategies:
        try:
            return strategy(json_str)
        except (json.JSONDecodeError, RuntimeError) as e:
            last_exc = e
    raise RuntimeError(
        f"LLM 返回了无效的 JSON（已尝试全部3种解析策略）。"
        f"请重新运行 radio morning。"
    ) from last_exc


_JSON_FIELD_RX = re.compile(
    r'"(opening_greeting|closing_words|title|artist|intro_script|outro_script)"\s*:\s*"([^"]*)"',
    re.DOTALL,
)


def _parse_aggressive(text: str) -> dict:
    """Last-resort JSON extraction: regex each field's value."""
    fields: dict[str, str | list] = {}
    for m in _JSON_FIELD_RX.finditer(text):
        key = m.group(1)
        value = m.group(2)
        value = value.replace("\\n", "\n").replace("\\r", "").replace("\\t", "\t")
        if key in ("opening_greeting", "closing_words"):
            fields[key] = value

    # Extract songs via a separate regex
    song_blocks = re.split(r'\}\s*,\s*\{', text.split('"songs"')[1].split('"closing_words"')[0] if '"songs"' in text and '"closing_words"' in text else text)
    songs = []
    for block in song_blocks:
        title_m = re.search(r'"title"\s*:\s*"([^"]*)"', block)
        artist_m = re.search(r'"artist"\s*:\s*"([^"]*)"', block)
        intro_m = re.search(r'"intro_script"\s*:\s*"([^"]*)"', block)
        outro_m = re.search(r'"outro_script"\s*:\s*"([^"]*)"', block)
        if title_m and artist_m:
            songs.append({
                "title": title_m.group(1),
                "artist": artist_m.group(1),
                "intro_script": (intro_m.group(1) if intro_m else "").replace("\\n", "\n"),
                "outro_script": (outro_m.group(1) if outro_m else "").replace("\\n", "\n"),
            })

    fields["songs"] = songs
    if "opening_greeting" not in fields or not fields["songs"]:
        raise RuntimeError("Could not extract valid script from JSON")
    if "closing_words" not in fields:
        fields["closing_words"] = ""
    return fields


GENERATOR_DONE = object()


def generate_script_streaming(
    config: AppConfig,
    profile: dict,
    recent_listens: list[dict],
    vibe: str = "",
    client: OpenAI | None = None,
):
    """
    Stream LLM tokens, then yield GENERATOR_DONE sentinel and the parsed dict.

    Usage:
        stream = generate_script_streaming(config, profile, listens, vibe)
        script_data = None
        for chunk in stream:
            if chunk is GENERATOR_DONE:
                break
            print(chunk, end="", flush=True)
        script_data = next(stream)  # the parsed dict
    """
    if client is None:
        client = _build_client(config)

    system_prompt = _build_system_prompt(config, profile, recent_listens, vibe)
    logger.info("streaming DJ script", vibe=bool(vibe), recent_count=len(recent_listens))
    logging.getLogger("httpx").setLevel(logging.WARNING)

    stream = client.chat.completions.create(
        model=config.openrouter.model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "请开始你的电台节目。"},
        ],
        stream=True,
        max_tokens=8192,
    )

    full_text = ""
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            text = chunk.choices[0].delta.content
            full_text += text
            yield text

    yield GENERATOR_DONE
    yield _parse_llm_output(full_text)
