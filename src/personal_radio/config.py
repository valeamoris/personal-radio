"""Configuration loader for Personal Radio."""
from dataclasses import dataclass
from pathlib import Path

import structlog
import yaml
from pydantic import BaseModel, Field

logger = structlog.get_logger()

FEELUOWN_HOME = Path.home() / ".FeelUOwn"
CONFIG_DIR = FEELUOWN_HOME / "config"
EXAMPLE_CONFIG = CONFIG_DIR / "example.yaml"
REAL_CONFIG = CONFIG_DIR / "config.yaml"


class QQMusicConfig(BaseModel):
    cookie: str


class OpenRouterConfig(BaseModel):
    api_key: str
    model: str = "anthropic/claude-sonnet-4"


class TTSConfig(BaseModel):
    app_id: str
    access_token: str
    resource_id: str = ""
    voice_type: str = "BV701_streaming"
    base_url: str = "https://openspeech.bytedance.com/api/v1/tts"
    v3_base_url: str = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"


@dataclass
class TTSOptions:
    text_type: str = "plain"
    emotion: str = ""
    emotion_scale: int = 0
    speech_rate: int = 0
    context_texts: list[str] | None = None


class DJShowConfig(BaseModel):
    intro_max_chars: int = 200
    outro_max_chars: int = 100
    songs_per_show: int = 7
    language: str = "zh-CN"


class DJConfig(BaseModel):
    name: str = "老周"
    persona: str = ""
    show: DJShowConfig = Field(default_factory=DJShowConfig)


class AppConfig(BaseModel):
    qqmusic: QQMusicConfig
    openrouter: OpenRouterConfig
    tts: TTSConfig
    dj: DJConfig = Field(default_factory=DJConfig)

    @classmethod
    def load(cls) -> "AppConfig":
        if not REAL_CONFIG.exists():
            logger.error("config file not found", path=str(REAL_CONFIG))
            raise FileNotFoundError(
                f"配置文件未找到: {REAL_CONFIG}\n"
                f"请复制 {EXAMPLE_CONFIG} 为 {REAL_CONFIG} 并填入你的凭证"
            )
        with open(REAL_CONFIG) as f:
            data = yaml.safe_load(f)
        return cls.model_validate(data)
