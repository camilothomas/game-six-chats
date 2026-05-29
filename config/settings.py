from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_REQUIRED_KEYS = [
    "XAI_API_KEY",
    "XAI_BASE_URL",
    "XAI_REALTIME_URL",
    "XAI_VOICE_MODEL",
    "XAI_CHAT_MODEL",
    "XAI_IMAGE_MODEL",
]


@dataclass(frozen=True)
class Settings:
    xai_api_key: str
    xai_base_url: str
    xai_realtime_url: str
    voice_model: str
    chat_model: str
    image_model: str
    tts_voice: str
    output_dir: Path
    log_level: str


def load_settings() -> Settings:
    """
    Load settings from environment (via .env if present).
    Raises EnvironmentError listing every missing required key.
    Creates output_dir if it does not exist.
    """
    load_dotenv()

    missing = [k for k in _REQUIRED_KEYS if not os.getenv(k)]
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}\n"
            "Copy .env.example to .env and fill in your values."
        )

    output_dir = Path(os.getenv("OUTPUT_DIR", "./output"))
    output_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        xai_api_key=os.environ["XAI_API_KEY"],
        xai_base_url=os.environ["XAI_BASE_URL"],
        xai_realtime_url=os.environ["XAI_REALTIME_URL"],
        voice_model=os.environ["XAI_VOICE_MODEL"],
        chat_model=os.environ["XAI_CHAT_MODEL"],
        image_model=os.environ["XAI_IMAGE_MODEL"],
        tts_voice=os.getenv("XAI_TTS_VOICE", "Ara"),
        output_dir=output_dir,
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
