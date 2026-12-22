from pathlib import Path

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    deepgram_api_key: str
    groq_api_key: str
    cartesia_api_key: str
    stt_model: str = "nova-3"
    llm_model: str = "openai/gpt-oss-20b"
    llm_reasoning_effort: str = "low"
    tts_model: str = "sonic-3.6"
    tts_voice_id: str = "228fca29-3a0a-435c-8728-5cb483251068"
    cartesia_version: str = "2026-08-14"
    draft_enabled: bool = True
    draft_silence_ms: int = 150
    end_silence_ms: int = 300
    barge_in_ms: int = 180
    playback_buffer_ms: int = 100
    turn_log_path: str = "logs/turns.jsonl"


def load_settings(env_file: str | None = ".env") -> Settings:
    path = BACKEND_DIR / env_file if env_file else None
    try:
        settings = Settings(_env_file=path)
    except ValidationError as error:
        # Never echo input values: they may be keys.
        names = ", ".join(str(e["loc"][0]).upper() for e in error.errors())
        raise SystemExit(f"Missing or invalid settings: {names}. Set them in backend/.env.") from None
    empty = [n.upper() for n in ("deepgram_api_key", "groq_api_key", "cartesia_api_key") if not getattr(settings, n)]
    if empty:
        raise SystemExit(f"Missing or invalid settings: {', '.join(empty)}. Set them in backend/.env.")
    return settings
