"""CLI entry point — typer-based command interface."""
from datetime import datetime

import structlog
import typer

from personal_radio.config import AppConfig, TTSOptions
from personal_radio.dj import generate_script_streaming, GENERATOR_DONE
from personal_radio.memory import (
    get_conn,
    init_db,
    load_profile,
    get_recent_listens,
    get_last_diary_entry,
    log_listen,
    save_diary_entry,
)
from personal_radio.models import RadioScript, PlayableShow, ResolvedSong

LISTEN_ACTION_PLAYED = "played"
LISTEN_ACTION_SKIPPED = "skipped"
LISTEN_ACTION_LIKED = "liked"
from personal_radio.player import Player
from personal_radio.qqmusic import search, get_play_url, AuthError, QQMusicError
from personal_radio.tts import synthesize_to_file, TTSError

app = typer.Typer(
    name="radio",
    help="📻 个人 AI 电台 — 你的私人 DJ",
)
logger = structlog.get_logger()


def _tts(text: str, config: AppConfig, options: TTSOptions | None = None) -> str | None:
    """Synthesize TTS, return file path or None on failure."""
    try:
        return str(synthesize_to_file(
            text,
            config.tts.app_id,
            config.tts.access_token,
            config.tts.voice_type,
            config.tts.base_url,
            resource_id=config.tts.resource_id,
            options=options,
        ))
    except TTSError:
        return None


def _song_dict(s: dict, title_k: str = "_qqmusic_title", artist_k: str = "_qqmusic_artist") -> dict:
    """Build a Song-compatible dict from a resolved song record, preserving TTS fields."""
    return {
        "title": s[title_k],
        "artist": s[artist_k],
        "intro_script": s.get("intro_script", ""),
        "intro_emotion": s.get("intro_emotion", ""),
        "intro_emotion_scale": s.get("intro_emotion_scale", 0),
        "intro_context_text": s.get("intro_context_text", ""),
        "outro_script": s.get("outro_script", ""),
    }


def _resolve_songs(
    cookie: str,
    songs: list[dict],
) -> list[dict]:
    """Resolve LLM song dicts to QQ Music playable tracks via batch search."""
    resolved: list[dict] = []
    for song in songs:
        title = song["title"]
        artist = song["artist"]
        results = search(cookie, title, artist, limit=3)
        if results:
            r = results[0]
        else:
            results = search(cookie, "", artist, limit=5)
            if results:
                r = results[0]
            else:
                print(f"  ❓ {title} — {artist} (未找到)")
                continue
        song["_qqmusic_id"] = r.song_id
        song["_qqmusic_title"] = r.title
        song["_qqmusic_artist"] = r.artist
        resolved.append(song)
        print(f"  ✅ {r.title} — {r.artist}")
    return resolved


def _resolve_play_urls(
    cookie: str,
    resolved: list[dict],
) -> list[dict]:
    """Batch-resolve play URLs for all songs in parallel."""
    playable: list[dict] = []
    for song in resolved:
        try:
            url = get_play_url(cookie, song["_qqmusic_id"])
        except QQMusicError:
            url = None
        if url:
            song["_play_url"] = url
            playable.append(song)
        else:
            print(f"  ⚠️  {song['_qqmusic_title']} — 无法获取播放链接")
    return playable


def _make_opts(emotion, scale, context_text):
    """Build TTSOptions if any TTS control field is set."""
    if emotion or context_text:
        texts = [context_text] if context_text else None
        return TTSOptions(emotion=emotion, emotion_scale=scale, context_texts=texts)
    return None


def _run_show(player: Player, config: AppConfig, greeting: str, songs: list[dict], closing: str, conn, session_id: str, opening_emotion: str = "", opening_emotion_scale: int = 0, opening_context_text: str = ""):
    """Play the radio show: greeting → songs with intros/outros → closing.

    All TTS is pre-generated before playback starts, avoiding pauses during the show.
    """

    # ── Pre-generate all TTS ──
    greet_opts = _make_opts(opening_emotion, opening_emotion_scale, opening_context_text)
    tts_queue: list[dict] = []
    total = 1 + len(songs) + (1 if closing else 0)
    print(f"\n🎙️  预生成语音 ({total} 段)...")

    path = _tts(greeting, config, options=greet_opts)
    tts_queue.append({"type": "greeting", "path": path})
    print(f"  ✅ 开场 — {greeting[:30]}...")

    for i, song in enumerate(songs):
        intro = song.get("intro_script", "")
        if intro:
            intro_opts = _make_opts(
                song.get("intro_emotion", ""),
                song.get("intro_emotion_scale", 0),
                song.get("intro_context_text", ""),
            )
            path = _tts(intro, config, options=intro_opts)
        else:
            path = None
        tts_queue.append({"type": "intro", "path": path, "song": song})
        label = "✅" if path else "⏭️"
        print(f"  {label} 介绍 {i+1}/{len(songs)} — {song.get('intro_script', '')[:30]}...")

    if closing:
        path = _tts(closing, config)
        tts_queue.append({"type": "closing", "path": path})
        print(f"  ✅ 结尾 — {closing[:30]}...")

    print()

    # ── Play ──
    for item in tts_queue:
        if item["type"] == "greeting":
            if item["path"]:
                player.play_tts(item["path"])

        elif item["type"] == "intro":
            song = item["song"]
            print(f"\n▶️  {song['_qqmusic_title']} — {song['_qqmusic_artist']}")
            if item["path"]:
                player.play_with_intro(item["path"], song["_play_url"])
            else:
                player.play_song(song["_play_url"])
            log_listen(conn, song["_qqmusic_title"], song["_qqmusic_artist"],
                       song.get("_qqmusic_id", ""), LISTEN_ACTION_PLAYED, session_id)
            outro = song.get("outro_script", "")
            if outro:
                path = _tts(outro, config)
                if path:
                    player.play_tts(path)

        elif item["type"] == "closing":
            if item["path"]:
                player.play_tts(item["path"])


@app.command()
def morning(
    resume: str = typer.Option("", "--resume", "-r", help="从指定阶段恢复: llm, search, playurl, done"),
    vibe: str = typer.Option("", "--vibe", "-v", help="今天的心情/状态描述"),
):
    """启动晨间电台节目

    --resume 阶段说明：
      llm     = 跳过 LLM 生成，从歌曲搜索开始
      search  = 跳过搜索，从获取播放链接开始
      playurl = 跳过获取链接，从播放开始
      done    = 直接播放已完整保存的节目
    """
    try:
        config = AppConfig.load()
    except FileNotFoundError as e:
        print(f"❌ {e}")
        raise typer.Exit(code=1)

    STAGES = ("", "llm", "search", "playurl", "done")
    resume_from = resume

    playable: list[dict] = []
    conn = None
    session_id = f"morning-{datetime.now().strftime('%Y%m%d-%H%M')}"

    # ── Stage: LLM generation ──
    init_db()
    conn = get_conn()

    if resume_from not in ("llm", "search", "playurl", "done"):
        print("📻 正在启动个人电台...")
        profile = load_profile(conn)
        recent_listens = get_recent_listens(conn)

        print(f"🎙️  DJ {config.dj.name} 正在为你准备今天的节目...")
        if vibe:
            print(f"💭 心情: {vibe}")

        print()
        print("─" * 58)
        try:
            stream = generate_script_streaming(config, profile, recent_listens, vibe)
            script_data = None
            for chunk in stream:
                if chunk is GENERATOR_DONE:
                    continue
                if isinstance(chunk, dict):
                    script_data = chunk
                else:
                    print(chunk, end="", flush=True)
        except RuntimeError as e:
            print(f"\n❌ {e}")
            raise typer.Exit(code=1)
        print()
        print("─" * 58)
        print()

        if script_data is None:
            print("❌ LLM 返回解析失败。请重新运行。")
            raise typer.Exit(code=1)

        script = RadioScript.from_llm_json(script_data)
        greeting = script.opening_greeting
        songs_raw = [s.model_dump() for s in script.songs]
        closing = script.closing_words

        # Save after LLM stage
        script.to_showfile("llm")
    else:
        print(f"📻 从 --resume {resume_from} 恢复...")
        script = RadioScript.from_showfile("llm")
        if script is None:
            print("❌ 没有找到 LLM 阶段的保存文件。请运行 radio morning 创建新节目。")
            raise typer.Exit(code=1)
        greeting = script.opening_greeting
        songs_raw = [s.model_dump() for s in script.songs]
        closing = script.closing_words

    # ── Stage: Song search ──
    if resume_from not in ("search", "playurl", "done"):
        print("🔍 正在查找歌曲...")
        try:
            resolved = _resolve_songs(config.qqmusic.cookie, songs_raw)
        except AuthError:
            print("❌ QQ Music Cookie 已过期。请运行: radio cookie-refresh")
            raise typer.Exit(code=1)
        if not resolved:
            print("❌ 没有找到任何可播放的歌曲。请稍后重试。")
            raise typer.Exit(code=1)
        # Save after search stage
        RadioScript(
            opening_greeting=greeting,
            opening_emotion=script.opening_emotion,
            opening_emotion_scale=script.opening_emotion_scale,
            opening_context_text=script.opening_context_text,
            songs=[_song_dict(s) for s in resolved],
            closing_words=closing,
        ).to_showfile("search")
    else:
        print("⏭️  跳过歌曲搜索...")

    # ── Stage: Play URL resolution ──
    if resume_from not in ("playurl", "done"):
        print()
        print("🔗 正在获取播放链接...")
        if resume_from == "search":
            # Load resolved songs from search stage
            script = RadioScript.from_showfile("search")
            resolved = [dict(
                _qqmusic_title=s["title"], _qqmusic_artist=s["artist"],
                intro_script=s.get("intro_script", ""),
                intro_emotion=s.get("intro_emotion", ""),
                intro_emotion_scale=s.get("intro_emotion_scale", 0),
                intro_context_text=s.get("intro_context_text", ""),
                outro_script=s.get("outro_script", ""),
            ) for s in script.songs] if script else []
        try:
            playable = _resolve_play_urls(config.qqmusic.cookie, resolved)
        except AuthError:
            print("❌ QQ Music Cookie 已过期。请运行: radio cookie-refresh")
            raise typer.Exit(code=1)
        if not playable:
            print("❌ 没有可播放的歌曲。请稍后重试。")
            raise typer.Exit(code=1)
        # Save after play URL stage
        RadioScript(
            opening_greeting=greeting,
            opening_emotion=script.opening_emotion,
            opening_emotion_scale=script.opening_emotion_scale,
            opening_context_text=script.opening_context_text,
            songs=[_song_dict(s) for s in playable],
            closing_words=closing,
        ).to_showfile("playurl")
        # Also save full playable show for instant resume
        PlayableShow(
            opening_greeting=greeting,
            songs=[ResolvedSong(
                title=s.get("_qqmusic_title", ""),
                artist=s.get("_qqmusic_artist", ""),
                qqmusic_id=s.get("_qqmusic_id", ""),
                qqmusic_title=s.get("_qqmusic_title", ""),
                qqmusic_artist=s.get("_qqmusic_artist", ""),
                intro_script=s.get("intro_script", ""),
                outro_script=s.get("outro_script", ""),
                play_url=s.get("_play_url", ""),
            ) for s in playable],
            closing_words=closing,
        ).to_showfile()
    else:
        print("⏭️  跳过播放链接获取...")

    if resume_from == "done":
        full = PlayableShow.from_showfile()
        if full is None:
            print("❌ 没有找到完整节目。请运行 radio morning 创建新节目。")
            raise typer.Exit(code=1)
        greeting = full.opening_greeting
        playable = [dict(
            _qqmusic_title=s.qqmusic_title,
            _qqmusic_artist=s.qqmusic_artist,
            _play_url=s.play_url,
            intro_script=s.intro_script,
            outro_script=s.outro_script,
        ) for s in full.songs]
        closing = full.closing_words

    print()
    print(f"🎧 开始播放 — 共 {len(playable)} 首歌")

    player = Player()
    player.start()

    _run_show(player, config, greeting, playable, closing, conn, session_id,
              opening_emotion=script.opening_emotion,
              opening_emotion_scale=script.opening_emotion_scale,
              opening_context_text=script.opening_context_text)

    if conn:
        diary_lines = "\n".join(
            f"  - {s['_qqmusic_title']} — {s['_qqmusic_artist']}" for s in playable
        )
        save_diary_entry(conn, (
            f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            f"{greeting}\n\n"
            f"🎵 播放了 {len(playable)} 首歌:\n{diary_lines}"
        ), session_id)

    player.stop()
    print(f"\n👋 {closing}")
    resume_hint = ""
    if not resume:
        resume_hint = " — 中断可用 radio morning --resume done"
    print(f"\n📝 节目已保存{resume_hint}")
    if conn:
        conn.close()


@app.command()
def vibe(
    text: str = typer.Argument(..., help="描述你的心情或需求"),
):
    """根据心情播放定制电台节目"""
    morning(vibe=text)


@app.command()
def diary():
    """查看收听日记"""
    init_db()
    conn = get_conn()
    entry = get_last_diary_entry(conn)
    if entry:
        print(entry)
    else:
        print("📝 还没有收听记录。运行 radio morning 开始你的第一次电台体验！")
    conn.close()


@app.command()
def cookie_refresh():
    """获取 QQ Music Cookie 的帮助指引"""
    print("""
🍪 QQ Music Cookie 更新指南

1. 在浏览器中打开 https://y.qq.com 并登录你的 QQ 音乐账号
2. 打开开发者工具 (F12 或 Cmd+Opt+I)
3. 切换到 Application (应用) 标签
4. 在左侧 Storage → Cookies → y.qq.com
5. 复制所有 Cookie (可以用 "Copy All" 或手动复制拼接)
6. 粘贴到 config/config.yaml 中:

   qqmusic:
     cookie: "你复制的 Cookie 字符串"

   （注意保留引号）

7. 保存文件后运行 radio morning 验证是否生效
""")


@app.command()
def status():
    """查看电台状态"""
    init_db()
    conn = get_conn()
    try:
        recent = get_recent_listens(conn, limit=1)
    finally:
        conn.close()

    if recent:
        last = recent[0]
        print(f"🎧 上次收听: {last['song_title']} — {last['artist']}")
        print(f"   时间: {last['played_at']}")
    else:
        print("📻 个人电台已就绪")
        print("   还没有收听记录 — 运行 radio morning 开始！")


def main():
    app()


if __name__ == "__main__":
    main()
