"""FeelUOwn Plugin: AI DJ Personal Radio.
Place at ~/.fuorc/plugins/fuo_personal_radio.py or symlink.
"""
import asyncio
import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp

__alias__ = "personal_radio"
__desc__ = "AI DJ 个人电台"
__version__ = "0.1.0"

logger = logging.getLogger(__name__)

_RADIO_ITEM_TEXT = "🎙️ 个人电台"
_enabled = False
_radio_item = None


def _setup_path() -> Path | None:
    """Add src/ to sys.path so personal_radio modules are importable."""
    for candidate in (
        Path(__file__).resolve().parent / "src",
        Path.cwd() / "src",
    ):
        if (candidate / "personal_radio").is_dir():
            p = str(candidate)
            if p not in sys.path:
                sys.path.insert(0, p)
            return candidate
    return None


def enable(app: "GuiApp"):
    global _enabled, _radio_item
    if _enabled:
        return

    src = _setup_path()
    if src is None:
        logger.warning(
            "personal_radio: cannot find src/personal_radio/ — "
            "plugin loaded but DJ features unavailable"
        )
        return

    # Import project modules after path setup
    from feeluown.gui.uimodels.my_music import MyMusicUiManager  # noqa: E402

    item = MyMusicUiManager.create_item(_RADIO_ITEM_TEXT)
    item.clicked.connect(lambda: _on_radio_clicked(app))
    app.mymusic_uimgr.add_item(item)

    try:
        app.hotkey_manager.register("Ctrl+M", lambda: _on_radio_clicked(app))
    except Exception:
        pass

    _radio_item = item
    _enabled = True
    logger.info("personal_radio: DJ plugin enabled")


def disable(app: "GuiApp"):
    global _enabled, _radio_item
    if not _enabled:
        return
    app.mymusic_uimgr.clear()
    _radio_item = None
    _enabled = False
    logger.info("personal_radio: DJ plugin disabled")


def _on_radio_clicked(app: "GuiApp"):
    """Open the DJ page when sidebar item is clicked."""
    from PyQt6.QtWidgets import (
        QWidget, QVBoxLayout, QPushButton, QTextEdit, QLabel,
        QScrollArea, QFrame,
    )
    from feeluown.gui.widgets import AIButton
    from feeluown.i18n import t

    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(16)

    title = QLabel("🎙️ 个人电台 — AI DJ 老周")
    title.setStyleSheet("font-size: 20px; font-weight: bold;")
    layout.addWidget(title)

    subtitle = QLabel("让老周为你挑选音乐，聊聊歌曲背后的故事")
    subtitle.setStyleSheet("font-size: 14px; color: #888;")
    layout.addWidget(subtitle)

    layout.addSpacing(8)

    morning_btn = QPushButton("☀️  晨间电台 — 开启美好的一天")
    morning_btn.setMinimumHeight(48)
    morning_btn.setStyleSheet("font-size: 15px;")
    morning_btn.clicked.connect(lambda: _radio_morning_async(app, page))
    layout.addWidget(morning_btn)

    layout.addSpacing(4)

    vibe_label = QLabel("💭 心情电台 — 告诉我你今天的状态，我为你选歌")
    vibe_label.setStyleSheet("font-size: 14px; color: #888; margin-top: 8px;")
    layout.addWidget(vibe_label)

    vibe_input = QTextEdit()
    vibe_input.setMaximumHeight(80)
    vibe_input.setPlaceholderText("比如：刚跑完步，需要一些节奏感强的音乐...")
    layout.addWidget(vibe_input)

    vibe_btn = QPushButton("🎵  开始心情电台")
    vibe_btn.setMinimumHeight(40)
    vibe_btn.setStyleSheet("font-size: 15px;")
    vibe_btn.clicked.connect(
        lambda: _radio_vibe_async(app, vibe_input.toPlainText().strip(), page)
    )
    layout.addWidget(vibe_btn)

    layout.addSpacing(12)

    # Status area
    status = QLabel("")
    status.setStyleSheet("font-size: 13px; color: #aaa;")
    status.setWordWrap(True)
    layout.addWidget(status)
    setattr(page, "_status_label", status)  # noqa: B010

    layout.addStretch()

    # Show the DJ page in the right panel
    app.ui.right_panel.set_body(page)


def _radio_morning_async(app: "GuiApp", page):
    """Run morning radio in the background."""
    asyncio.ensure_future(_run_morning(app, page))


def _radio_vibe_async(app: "GuiApp", vibe: str, page):
    """Run vibe radio in the background."""
    asyncio.ensure_future(_run_vibe(app, vibe, page))


async def _run_morning(app: "GuiApp", page):
    _set_status(page, "🌅 正在准备你的晨间电台...")
    try:
        await _radio_show(app, page, vibe="")
    except Exception as e:
        _set_status(page, f"❌ 电台启动失败: {e}")
        logger.exception("radio_morning failed")


async def _run_vibe(app: "GuiApp", vibe: str, page):
    if not vibe:
        _set_status(page, "💡 请先输入你今天的心情或状态")
        return
    _set_status(page, "🎧 正在根据你的心情生成电台...")
    try:
        await _radio_show(app, page, vibe=vibe)
    except Exception as e:
        _set_status(page, f"❌ 电台启动失败: {e}")
        logger.exception("radio_vibe failed")


def _set_status(page, text: str):
    label = getattr(page, "_status_label", None)
    if label:
        label.setText(text)


# ---------------------------------------------------------------------------
# Public API — callable from tests and the GUI
# ---------------------------------------------------------------------------

async def radio_morning(app: "GuiApp"):
    """Public entry point for morning radio (no page widget needed)."""
    await _radio_show(app, page=None, vibe="")


async def radio_vibe(app: "GuiApp", vibe: str):
    """Public entry point for vibe radio."""
    await _radio_show(app, page=None, vibe=vibe)


async def _radio_show(app: "GuiApp", page, vibe: str = ""):
    """Core pipeline: LLM → TTS → QQ Music search → FFmpeg pre-mix → playlist."""
    from personal_radio.config import AppConfig, TTSOptions
    from personal_radio.dj import generate_script_streaming, GENERATOR_DONE
    from personal_radio.models import RadioScript
    from personal_radio.memory import get_conn, load_profile, get_recent_listens
    from personal_radio.mixer import pre_mix_tts_and_song, FFmpegNotFound
    from personal_radio.tts import synthesize_to_file

    config = AppConfig.load()
    conn = get_conn()

    # 1. Load listener context
    _set_status(page, "📖 正在了解你的音乐品味...")
    profile = load_profile(conn)
    listens = get_recent_listens(conn)

    # 2. Generate DJ script via LLM
    _set_status(page, "🤔 老周正在为你设计今天的节目...")
    client = None  # uses default from config
    stream = generate_script_streaming(config, profile, listens, vibe, client=client)

    # Consume streaming tokens (display in status for feedback)
    full_text = ""
    for chunk in stream:
        if chunk is GENERATOR_DONE:
            break
        full_text += chunk
        _set_status(page, f"🤔 老周正在构思... {min(len(full_text), 60)}")

    script_data = next(stream)
    script = RadioScript.from_llm_json(script_data)

    _set_status(page, f"✅ 节目已生成 — {len(script.songs)} 首歌，正在准备播放...")

    # 3. Pre-generate all TTS
    tts_queue = []  # list of (tts_path, song_dict)
    tts_cfg = config.tts
    opts_greeting = TTSOptions(
        emotion=script.opening_emotion,
        emotion_scale=script.opening_emotion_scale,
        context_texts=(
            [script.opening_context_text]
            if script.opening_context_text else None
        ),
    )

    try:
        greeting_path = synthesize_to_file(
            script.opening_greeting,
            tts_cfg.app_id, tts_cfg.access_token, tts_cfg.voice_type,
            tts_cfg.base_url, tts_cfg.resource_id, opts_greeting,
        )
        tts_queue.append(("greeting", greeting_path, None))
    except Exception as e:
        logger.warning("TTS greeting failed: %s", e)

    for song in script.songs:
        opts = TTSOptions(
            emotion=song.intro_emotion,
            emotion_scale=song.intro_emotion_scale,
            context_texts=(
                [song.intro_context_text]
                if song.intro_context_text else None
            ),
        )
        try:
            path = synthesize_to_file(
                song.intro_script,
                tts_cfg.app_id, tts_cfg.access_token, tts_cfg.voice_type,
                tts_cfg.base_url, tts_cfg.resource_id, opts,
            )
            tts_queue.append(("song", path, song))
        except Exception as e:
            logger.warning("TTS failed for %s: %s", song.title, e)
            tts_queue.append(("song", None, song))

    _set_status(page, f"🎤 TTS 生成完成 ({len(tts_queue)} 段)，正在搜索歌曲...")

    # 4. Search QQ Music + pre-mix + add to playlist
    app.playlist.clear()
    pre_mix_available = True

    for i, (kind, tts_path, song) in enumerate(tts_queue):
        if kind == "greeting":
            _set_status(page, "🔊 添加开场问候...")
            app.playlist.add(str(tts_path))
            continue

        _set_status(page, f"🔍 正在搜索: {song.title} - {song.artist} ({i + 1}/{len(tts_queue)})")

        # Search QQ Music
        results = []
        try:
            async for result in app.library.a_search(
                f"{song.title} {song.artist}",
                source_in=["qqmusic"],
                type_in=["song"],
            ):
                if result and result.songs:
                    results = result.songs
                    break
        except Exception as e:
            logger.warning("search failed for %s: %s", song.title, e)

        if not results:
            _set_status(page, f"⚠️ 未找到: {song.title} — 跳过")
            continue

        best = results[0]

        # Get media URL
        try:
            media, _ = app.library.get("qqmusic").song_select_media(best)
        except Exception:
            _set_status(page, f"⚠️ 无法获取播放链接: {song.title} — 跳过")
            continue

        if tts_path and pre_mix_available:
            try:
                pre_mix = pre_mix_tts_and_song(tts_path, media.url)
                app.playlist.add(str(pre_mix))
                app.playlist.add(best)
            except FFmpegNotFound:
                _set_status(page, "💡 ffmpeg 未安装，直接播放")
                pre_mix_available = False
                app.playlist.add(str(tts_path))
                app.playlist.add(best)
            except Exception as e:
                logger.warning("pre-mix failed: %s", e)
                app.playlist.add(str(tts_path))
                app.playlist.add(best)
        elif tts_path:
            app.playlist.add(str(tts_path))
            app.playlist.add(best)
        else:
            app.playlist.add(best)

    # 5. Start playback
    _set_status(page, "▶️  开始播放！享受你的个人电台 🎶")
    try:
        app.playlist.play()
    except Exception:
        pass

    conn.close()
