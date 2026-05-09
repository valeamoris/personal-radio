"""FeelUOwn Plugin: AI DJ Personal Radio.
Place at ~/.fuorc/plugins/fuo_personal_radio.py or symlink.
"""
import asyncio
import functools
import logging
import sys
import weakref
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

# TTS file registry — maps a stable identifier to a local mp3 file path.
# The TTSProvider looks up song identifiers here when FeelUOwn requests media.
_TTS_SOURCE = "personal_radio_tts"
_tts_registry: dict[str, str] = {}
_tts_provider_registered = False
_shutdown_fix_callback = None


def _is_signal_publisher_receiver_for_live_lyric(receiver) -> bool:
    if not isinstance(receiver, functools.partial):
        return False
    if not receiver.args or receiver.args[0] != "live_lyric.sentence_changed":
        return False
    func = receiver.func
    return (
        getattr(func, "__name__", "") == "publish"
        and getattr(func, "__self__", None) is not None
    )


def _remove_live_lyric_aio_receivers(app: "GuiApp") -> int:
    signal = getattr(getattr(app, "live_lyric", None), "sentence_changed", None)
    if signal is None:
        return 0

    removed = 0
    for receiver_entry in list(getattr(signal, "receivers", ())):
        if isinstance(receiver_entry, weakref.ReferenceType):
            receiver = receiver_entry()
        else:
            receiver = receiver_entry

        if receiver is None:
            continue
        if not _is_signal_publisher_receiver_for_live_lyric(receiver):
            continue

        signal.receivers.discard(receiver_entry)
        uid = (id(receiver.__self__), id(receiver.__func__)) if hasattr(
            receiver, "__func__"
        ) else id(receiver)
        signal.aioqueued_receiver_ids.discard(uid)
        removed += 1

    return removed


def _register_shutdown_fix(app: "GuiApp"):
    global _shutdown_fix_callback
    if _shutdown_fix_callback is not None:
        return

    def _on_shutdown(_):
        removed = _remove_live_lyric_aio_receivers(app)
        if removed:
            logger.info(
                "personal_radio: removed %d live_lyric aio receiver(s) on shutdown",
                removed,
            )

    _shutdown_fix_callback = _on_shutdown
    try:
        app.about_to_shutdown.connect(_shutdown_fix_callback, weak=False)
    except Exception:
        _shutdown_fix_callback = None


def _unregister_shutdown_fix(app: "GuiApp"):
    global _shutdown_fix_callback
    if _shutdown_fix_callback is None:
        return
    try:
        app.about_to_shutdown.disconnect(_shutdown_fix_callback)
    except Exception:
        pass
    _shutdown_fix_callback = None


def _ensure_tts_provider(app: "GuiApp"):
    """Register the TTS mini-provider if not already registered."""
    global _tts_provider_registered
    if _tts_provider_registered:
        return

    from feeluown.library import AbstractProvider, ProviderV2
    from feeluown.library.excs import MediaNotFound
    from feeluown.media import Media, Quality

    class TTSProvider(AbstractProvider, ProviderV2):
        class meta:
            identifier = _TTS_SOURCE
            name = "Personal Radio TTS"

        @property
        def identifier(self):
            return _TTS_SOURCE

        @property
        def name(self):
            return "Personal Radio TTS"

        def song_list_quality(self, song):
            return [Quality.Audio.sq]

        def song_get(self, identifier):
            """Return a SongModel for the given identifier.
            Required by ProviderV2.model_get → ProviderV2.song_get."""
            from feeluown.library.models import SongModel, BriefArtistModel
            return SongModel(
                identifier=identifier,
                source=_TTS_SOURCE,
                title="DJ Voice",
                artists=[
                    BriefArtistModel(
                        identifier="ai_dj",
                        source=_TTS_SOURCE,
                        name="AI DJ 老周",
                    )
                ],
                duration=5000,
            )

        def song_get_media(self, song, quality=None):
            """Serve TTS file. ProviderV2._select_media calls this internally."""
            filepath = _tts_registry.get(song.identifier)
            logger.error(
                "TTS provider song_get_media: identifier=%s found=%s keys=%s",
                song.identifier,
                filepath is not None,
                list(_tts_registry.keys()),
            )
            if filepath:
                return Media(filepath)
            raise MediaNotFound

    try:
        app.library.register(TTSProvider())
        _tts_provider_registered = True
        logger.info("personal_radio: TTS provider registered")
    except Exception:
        pass


def _make_tts_model(tts_path: str, title: str, artist: str = "AI DJ 老周") -> "Any":
    """Create a BriefSongModel for a TTS segment."""
    import hashlib
    from feeluown.library.models import BriefSongModel

    uid = hashlib.md5(tts_path.encode()).hexdigest()[:12]
    _tts_registry[uid] = tts_path
    model = BriefSongModel(
        identifier=uid,
        source=_TTS_SOURCE,
        title=title,
        artists_name=artist,
        duration_ms="00:05",
    )
    logger.error(
        "TTS registry add: uid=%s path=%s model_identifier=%s",
        uid, tts_path[:60], model.identifier,
    )
    return model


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

    # Clear stale playlist state from previous session — TTS files
    # are regenerated each run and the registry starts empty.
    try:
        app.playlist.clear()
    except Exception:
        pass

    src = _setup_path()
    if src is None:
        logger.warning(
            "personal_radio: cannot find src/personal_radio/ — "
            "plugin loaded but DJ features unavailable"
        )
        return

    # Import project modules after path setup
    from feeluown.gui.uimodels.my_music import MyMusicUiManager  # noqa: E402

    _ensure_tts_provider(app)
    _register_shutdown_fix(app)

    item = MyMusicUiManager.create_item(_RADIO_ITEM_TEXT)
    # Signal.connect uses weak references by default, so lambdas get GC'd.
    # Use weak=False to keep a strong reference.
    item.clicked.connect(lambda: _on_radio_clicked(app), weak=False)
    app.mymusic_uimgr.add_item(item)

    # The MyMusic sidebar container is hidden by default in ProviderBar.setup_ui().
    # Show it so our item is actually visible.
    app.ui.left_panel.my_music_con.show()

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
    app.ui.left_panel.my_music_con.hide()
    _unregister_shutdown_fix(app)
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

    layout.addSpacing(8)

    # Resume button — visible only when a saved show exists
    from personal_radio.show_store import ShowStore
    resume_btn = QPushButton("📻 继续上次电台")
    resume_btn.setMinimumHeight(36)
    resume_btn.setStyleSheet("font-size: 14px; color: #666;")
    resume_btn.clicked.connect(lambda: _resume_async(app, page))
    layout.addWidget(resume_btn)

    if not ShowStore().has_playable_show():
        resume_btn.setVisible(False)
        resume_btn.setEnabled(False)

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


def _resume_async(app: "GuiApp", page):
    """Run resume show in the background."""
    asyncio.ensure_future(_run_resume(app, page))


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


async def _run_resume(app: "GuiApp", page):
    """Resume last saved show."""
    _set_status(page, "📻 正在恢复上次的电台...")
    try:
        await resume_show(app)
        _set_status(page, "▶️  继续播放！享受你的个人电台 🎶")
    except FileNotFoundError:
        _set_status(page, "💡 没有找到上次保存的电台")
    except Exception as e:
        _set_status(page, f"❌ 恢复失败: {e}")
        logger.exception("resume_show failed")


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


def _tts_options(emotion: str, emotion_scale: int, context_text: str):
    from personal_radio.config import TTSOptions

    return TTSOptions(
        emotion=emotion,
        emotion_scale=emotion_scale,
        context_texts=[context_text] if context_text else None,
    )


def _synthesize_speech(text: str, tts_cfg, opts, label: str):
    if not text:
        return None

    from personal_radio import tts

    try:
        return tts.synthesize_to_file(
            text,
            tts_cfg.app_id,
            tts_cfg.access_token,
            tts_cfg.voice_type,
            tts_cfg.base_url,
            tts_cfg.resource_id,
            opts,
        )
    except Exception as e:
        logger.warning("TTS %s failed: %s", label, e)
        return None


async def _synthesize_saved_greeting(saved, tts_cfg):
    opts = _tts_options(
        saved.opening_emotion,
        saved.opening_emotion_scale,
        saved.opening_context_text,
    )
    return await asyncio.to_thread(
        _synthesize_speech, saved.opening_greeting, tts_cfg, opts, "greeting"
    )


async def _synthesize_saved_intro(song, tts_cfg):
    opts = _tts_options(
        song.intro_emotion,
        song.intro_emotion_scale,
        song.intro_context_text,
    )
    return await asyncio.to_thread(
        _synthesize_speech, song.intro_script, tts_cfg, opts, "intro"
    )


def _make_saved_qqmusic_model(song):
    from feeluown.library.models import BriefSongModel

    return BriefSongModel(
        identifier=song.qqmusic_id,
        source="qqmusic",
        title=song.qqmusic_title or song.title,
        artists_name=song.qqmusic_artist or song.artist,
    )


async def _playlist_models_from_saved_show(saved, tts_cfg) -> list:
    song_models: list = []

    greet_path = await _synthesize_saved_greeting(saved, tts_cfg)
    if greet_path:
        song_models.append(_make_tts_model(str(greet_path), "🎙️ 开场问候"))

    for song in saved.songs:
        intro_path = None
        if song.intro_script:
            intro_path = await _synthesize_saved_intro(song, tts_cfg)
        if intro_path:
            song_models.append(
                _make_tts_model(str(intro_path), f"🎙️ {song.title}介绍")
            )
        song_models.append(_make_saved_qqmusic_model(song))

    return song_models


async def resume_show(app: "GuiApp", show_store=None):
    """Resume the last saved show without re-running QQ Music search."""
    from personal_radio.config import AppConfig
    from personal_radio.show_store import ShowStore

    store = show_store or ShowStore()
    saved = store.load_playable_show()
    if saved is None:
        raise FileNotFoundError("No saved show found")

    config = AppConfig.load()
    song_models = await _playlist_models_from_saved_show(saved, config.tts)

    app.playlist.set_models(song_models, next_=True)


def _save_resolved_show(show_store, script, resolved: list):
    if not resolved:
        return None

    from personal_radio.show_store import build_playable_show

    show = build_playable_show(script, resolved)
    return show_store.save_playable_show(show)


async def _radio_show(app: "GuiApp", page, vibe: str = "", show_store=None):
    """Core pipeline: LLM → TTS → QQ Music search → FFmpeg pre-mix → playlist.

    All blocking IO (LLM streaming, TTS HTTP, FFmpeg subprocess) runs via
    asyncio.to_thread() so the Qt main thread stays responsive.
    """
    import asyncio as _asyncio
    from personal_radio.config import AppConfig
    from personal_radio.dj import generate_script_streaming, GENERATOR_DONE
    from personal_radio.models import RadioScript
    from personal_radio.memory import get_conn, load_profile, get_recent_listens
    from personal_radio.show_store import ShowStore

    config = AppConfig.load()
    conn = get_conn()
    store = show_store or ShowStore()

    # 1. Load listener context
    _set_status(page, "📖 正在了解你的音乐品味...")
    profile = load_profile(conn)
    listens = get_recent_listens(conn)

    # 2. Generate DJ script via LLM — offload blocking HTTP stream to thread
    _set_status(page, "🤔 老周正在为你设计今天的节目...")

    def _run_llm():
        stream = generate_script_streaming(config, profile, listens, vibe, client=None)
        full_text = ""
        for chunk in stream:
            if chunk is GENERATOR_DONE:
                break
            full_text += chunk
        script_data = next(stream)
        return full_text, script_data

    full_text, script_data = await _asyncio.to_thread(_run_llm)
    logger.info(f"llm 返回结果{script_data}")
    _set_status(page, f"🤔 老周构思完成 ({len(full_text)} 字)")
    script = RadioScript.from_llm_json(script_data)
    _set_status(page, f"✅ 节目已生成 — {len(script.songs)} 首歌，正在准备播放...")

    # 3. Build playlist (TTS → search → pre-mix)
    resolved = await _build_playlist_from_script(app, page, script, config.tts)

    # 4. Save PlayableShow for resume-after-restart (only if we have songs)
    try:
        _save_resolved_show(store, script, resolved)
    except Exception:
        logger.warning("Failed to save PlayableShow", exc_info=True)

    # 5. Playback already started by set_models(next_=True) in pipeline
    _set_status(page, "▶️  开始播放！享受你的个人电台 🎶")

    conn.close()


async def _build_playlist_from_script(
    app: "GuiApp", page, script, tts_cfg
) -> list:
    """Build playlist from a RadioScript: TTS synthesis → QQ Music search → pre-mix.

    Offloads blocking IO via asyncio.to_thread so the Qt main thread stays responsive.
    Returns a list of ResolvedSong for persistence.
    """
    import asyncio as _asyncio
    from personal_radio.mixer import pre_mix_tts_and_song, FFmpegNotFound
    from personal_radio.models import ResolvedSong

    resolved: list = []

    # 3a. Pre-generate all TTS — offload blocking HTTP calls to threads
    tts_queue: list = []

    greeting_opts = _tts_options(
        script.opening_emotion,
        script.opening_emotion_scale,
        script.opening_context_text,
    )
    greeting_path = await _asyncio.to_thread(
        _synthesize_speech,
        script.opening_greeting,
        tts_cfg,
        greeting_opts,
        "greeting",
    )
    if greeting_path:
        tts_queue.append(("greeting", greeting_path, None))

    for song in script.songs:
        intro_opts = _tts_options(
            song.intro_emotion,
            song.intro_emotion_scale,
            song.intro_context_text,
        )
        path = await _asyncio.to_thread(
            _synthesize_speech,
            song.intro_script,
            tts_cfg,
            intro_opts,
            song.title,
        )
        tts_queue.append(("song", path, song))

    _set_status(page, f"🎤 TTS 生成完成 ({len(tts_queue)} 段)，正在搜索歌曲...")

    # 3b. Search QQ Music + pre-mix → build interleaved playlist
    song_models: list = []
    pre_mix_available = True

    # Add greeting TTS model at the start
    for kind, tts_path, _song in tts_queue:
        if kind == "greeting":
            _set_status(page, "🔊 添加开场问候...")
            song_models.append(_make_tts_model(
                str(tts_path), "🎙️ 开场问候"
            ))
            break

    for i, (kind, tts_path, song) in enumerate(tts_queue):
        if kind == "greeting":
            continue

        _set_status(page, f"🔍 正在搜索: {song.title} - {song.artist} ({i + 1}/{len(tts_queue)})")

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

        play_url = ""
        try:
            media, _ = await _asyncio.to_thread(
                app.library.get("qqmusic").song_select_media, best
            )
            play_url = media.url
        except Exception:
            _set_status(page, f"⚠️ 无法获取播放链接: {song.title} — 跳过")
            continue

        if tts_path and pre_mix_available:
            try:
                pre_mix = await _asyncio.to_thread(
                    pre_mix_tts_and_song, tts_path, play_url
                )
                # Insert pre-mixed TTS+music intro before the song
                song_models.append(_make_tts_model(
                    str(pre_mix), f"🎙️ {song.title}",
                ))
                song_models.append(best)
            except FFmpegNotFound:
                _set_status(page, "💡 ffmpeg 未安装，直接播放")
                pre_mix_available = False
                song_models.append(_make_tts_model(
                    str(tts_path), f"🎙️ {song.title}介绍",
                ))
                song_models.append(best)
            except Exception as e:
                logger.warning("pre-mix failed: %s", e)
                song_models.append(_make_tts_model(
                    str(tts_path), f"🎙️ {song.title}介绍",
                ))
                song_models.append(best)
        elif tts_path:
            song_models.append(_make_tts_model(
                str(tts_path), f"🎙️ {song.title}介绍",
            ))
            song_models.append(best)
        else:
            song_models.append(best)

        qq_artist = getattr(best, "artists_name", [song.artist])
        if isinstance(qq_artist, list) and len(qq_artist) > 0:
            qq_artist = qq_artist[0]
        else:
            qq_artist = song.artist

        resolved.append(ResolvedSong(
            title=song.title,
            artist=song.artist,
            qqmusic_id=getattr(best, "mid", ""),
            qqmusic_title=getattr(best, "title", song.title),
            qqmusic_artist=qq_artist,
            intro_script=song.intro_script,
            intro_emotion=song.intro_emotion,
            intro_emotion_scale=song.intro_emotion_scale,
            intro_context_text=song.intro_context_text,
            outro_script=song.outro_script,
            play_url=play_url,
        ))

    logger.error("TTS registry BEFORE set_models: keys=%s", list(_tts_registry.keys()))
    for m in song_models:
        logger.error(
            "Playlist model: source=%s identifier=%s title=%s",
            getattr(m, "source", "?"),
            getattr(m, "identifier", "?"),
            getattr(m, "title", "?"),
        )
    # Populate the FeelUOwn playlist and start playback
    app.playlist.set_models(song_models, next_=True)

    return resolved
