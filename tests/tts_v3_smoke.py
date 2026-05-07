#!/usr/bin/env python3
"""Smoke test V3 TTS API — test emotion + context_texts effects."""
import sys
sys.path.insert(0, "src")
import json

from personal_radio.config import AppConfig, TTSOptions
from personal_radio.tts import synthesize_to_file, TTSError
from personal_radio.player import Player
import time

config = AppConfig.load()
tts = config.tts

if not tts.resource_id:
    print("resource_id empty — using V1. Set resource_id: seed-tts-2.0 in config.yaml")
    sys.exit(1)

print(f"Speaker:  {tts.voice_type}")
print(f"Model:    {tts.resource_id}")
print()

# Each test: (label, text, emotion, emotion_scale, context_texts)
tests = [
    # --- 纯 emotion 控制 ---
    ("emotion=happy  scale=4",
     "太棒了！这首歌我特别喜欢，每次听到前奏就忍不住笑起来。",
     TTSOptions(emotion="happy", emotion_scale=4)),

    ("emotion=storytelling  scale=4",
     "这首歌写于1965年，Paul McCartney说他是在梦里听到这段旋律的。醒来后他赶紧跑到钢琴前弹了一遍，怕自己忘了。",
     TTSOptions(emotion="sad", emotion_scale=4)),

    # --- 语音指令 (context_texts) ---
    ("语音指令: 温暖老朋友聊天",
     "欢迎收听个人电台，我是你的DJ老周。今天天气特别好，我从歌单里挑了几首，希望陪你度过这个安静的早晨。",
     TTSOptions(context_texts=["用一种温暖亲切的语气说话，像个老朋友在聊天", "语速不要太快，稍微慢一点"])),

    ("语音指令: 低沉神秘讲故事",
     "这首歌背后有个故事。1969年的春天，George Harrison在录音室里随手弹了几个和弦，Lennon突然抬起头说，就是这个。",
     TTSOptions(context_texts=["用低沉、富有神秘感的语气讲述", "说到关键的地方稍微停顿一下，营造悬念"])),

    # --- 无情感对照 ---
    ("无情感/无指令 (plain)",
     "欢迎收听个人电台。这是一段没有任何情感标签和语音指令的对照文本。",
     None),
]

player = None
try:
    player = Player()
    player.start()

    for label, text, opts in tests:
        print(f"[{label}]")
        print(f"    文本: {text[:80]}...")
        try:
            kwargs = dict(
                app_id=tts.app_id,
                access_token=tts.access_token,
                voice_type=tts.voice_type,
                base_url=tts.base_url,
                resource_id=tts.resource_id,
            )
            if opts:
                kwargs["options"] = opts

            path = synthesize_to_file(text, **kwargs)
            print(f"    → {path}")
            player.play_tts(str(path))
        except TTSError as e:
            print(f"    ❌ {e}")
        print()

    print("Done. Compare:")
    print("  1-2: pure emotion param")
    print("  3-4: context_texts natural language instruction")
    print("  5:   plain text baseline")

finally:
    if player:
        time.sleep(0.5)
        player.stop()
