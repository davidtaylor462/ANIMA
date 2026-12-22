import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.config import BACKEND_DIR, load_settings
from app.emotion.rater import GroqRater
from app.memory.embed import Embedder
from app.memory.extract import GroqExtractor
from app.memory.service import MemoryService
from app.memory.store import MemoryStore
from app.pipeline.session import Session
from app.providers.llm import GroqLlm
from app.providers.stt import DeepgramStt
from app.providers.tts import CartesiaTts
from app.telemetry.turn_log import TurnLog
from app.transport.peer import PeerManager
from app.turn.smart_turn import SmartTurn
from app.turn.vad import SileroVad

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = load_settings()
VAD_MODEL = BACKEND_DIR / "models" / "silero_vad.onnx"
if not VAD_MODEL.exists():
    raise SystemExit("Voice detection model missing. Run: bash scripts/fetch_vad.sh")
turn_log = TurnLog(str(BACKEND_DIR / settings.turn_log_path))


def load_scorer() -> SmartTurn | None:
    if not settings.smart_turn_enabled:
        return None
    try:
        return SmartTurn(str(BACKEND_DIR / settings.smart_turn_model_path))
    except Exception as error:
        logging.getLogger(__name__).warning(
            "Smart Turn unavailable (%s); waiting %d ms of silence instead. Run: bash scripts/fetch_smart_turn.sh",
            type(error).__name__, settings.end_silence_ms,
        )
        return None


scorer = load_scorer()


def load_memory() -> MemoryService | None:
    if not settings.memory_enabled:
        return None
    try:
        embedder = Embedder(str(BACKEND_DIR / settings.embed_model_dir))
    except Exception as error:
        logging.getLogger(__name__).warning(
            "Memory is off (%s). Run: bash scripts/fetch_embedder.sh", type(error).__name__
        )
        return None
    return MemoryService(
        MemoryStore(str(BACKEND_DIR / settings.memory_path)),
        embedder,
        GroqExtractor(settings.groq_api_key, settings.memory_model or settings.rating_model),
        threshold=settings.memory_threshold, top_k=settings.memory_top_k, save_every=settings.memory_save_every,
    )


memory = load_memory()


def make_session(playback, send) -> Session:
    return Session(
        settings,
        SileroVad(str(VAD_MODEL)),
        DeepgramStt(settings.deepgram_api_key, settings.stt_model),
        GroqLlm(settings.groq_api_key, settings.llm_model, settings.llm_reasoning_effort),
        CartesiaTts(settings.cartesia_api_key, settings.tts_model, settings.tts_voice_id, settings.cartesia_version),
        playback,
        send,
        turn_log,
        scorer=scorer,
        memory=memory,
        rater=GroqRater(settings.groq_api_key, settings.rating_model) if settings.emotion_enabled else None,
    )


peers = PeerManager(make_session)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await peers.close()
    if memory:
        await memory.close()


app = FastAPI(lifespan=lifespan)


class Offer(BaseModel):
    sdp: str
    type: Literal["offer"]


@app.post("/offer")
async def offer(body: Offer) -> dict:
    try:
        return await peers.offer(body.sdp, body.type)
    except ValueError:
        raise HTTPException(400, "invalid offer") from None
