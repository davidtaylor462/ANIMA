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

    # Phase 2: turn-taking. Lists are given in .env as JSON, e.g. ["stop","wait"].
    smart_turn_enabled: bool = True
    smart_turn_model_path: str = "models/smart-turn-v3.2-cpu.onnx"
    smart_turn_threshold: float = 0.5
    smart_turn_timeout_ms: int = 100
    finished_silence_ms: int = 200
    unfinished_silence_ms: int = 1000
    duck_enabled: bool = True
    duck_gain: float = 0.2
    duck_no_words_ms: int = 600
    duck_max_speech_ms: int = 1000
    stop_phrases: list[str] = ["stop", "wait", "hold on"]
    listening_words: list[str] = ["mhm", "mm-hmm", "mm", "hmm", "yeah", "yep", "okay", "ok", "right", "uh-huh"]
    backchannel_enabled: bool = True
    backchannel_after_s: float = 4.0
    backchannel_interval_s: float = 6.0
    backchannel_gain: float = 0.5
    cut_in_enabled: bool = True
    cut_in_after_s: float = 30.0

    # Phase 3: mood. The rating uses its own model so it does not share the reply model's limits.
    emotion_enabled: bool = True
    rating_model: str = "openai/gpt-oss-120b"
    # Live moments: the rating also decides when to send a clip. Needs emotion_enabled.
    moments_enabled: bool = True
    moment_interval_s: float = 180.0  # between clips the user did not ask for

    # Phase 4: memory. An empty memory_model means the rating model.
    memory_enabled: bool = True
    memory_model: str = ""
    memory_path: str = "data/memory.db"
    embed_model_dir: str = "models/minilm"
    memory_threshold: float = 0.3
    memory_top_k: int = 3
    memory_save_every: int = 4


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
