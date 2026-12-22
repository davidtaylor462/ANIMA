# ANIMA Phase 1 Voice Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A localhost browser voice conversation with Anima: open mic, barge-in, and an honest latency display.

**Architecture:** The browser talks to a Python server over WebRTC (audio both ways plus a data channel). The server runs Silero VAD and Deepgram on the incoming audio; a session controller drafts a reply with Groq and Cartesia during the end-of-turn silence and releases it once the turn is confirmed.

**Tech Stack:** Python 3.12, uv, FastAPI, asyncio, aiortc, onnxruntime; React, Vite, TypeScript, Tailwind, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-21-phase-1-voice-loop-design.md`

## Global Constraints

- **Never run `git commit`, `git push`, or create or switch branches.** Stay on `main`. Each task ends by giving the user the files and a commit message; they commit.
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`.
- Python 3.12 with `uv`. Versions: `aiortc>=1.18`, `fastapi>=0.168`, `uvicorn>=0.58`, `websockets>=17`, `groq>=1.7`, `onnxruntime>=1.32`, `numpy>=2.5`, `pydantic-settings>=2.16`, `pytest>=9.2`, `pytest-asyncio>=1.5`.
- No blocking calls on the audio path. No mocked core logic; fakes live only in `tests/`.
- Tests use no network and no real keys.
- Keys come from `backend/.env`; never print or log them.
- Localhost, one conversation at a time, English only, dark theme.
- Defaults: draft silence 150 ms, end silence 300 ms, barge-in 180 ms, browser buffer allowance 100 ms.
- Audio: 16 kHz mono s16 into VAD and speech-to-text; 48 kHz mono s16 out.
- Models: `nova-3`, `openai/gpt-oss-20b` with reasoning effort `low`, `sonic-3.6`. All configurable.

## Review Focus

1. You resume speaking just after the turn is confirmed, before any reply is audible: one reply to the whole utterance, not two. (Task 6)
2. A cough or noise with no words: no model call, no history entry. (Task 6)
3. Audio from a cancelled synthesis arrives late: it is never played. (Tasks 4, 6)
4. A provider socket closes after an idle spell: the next turn reconnects. (Tasks 3, 4)
5. The page is reloaded or opened twice: the old session closes and voices never overlap. (Task 7)

---

## File Structure

```text
.gitignore
README.md
backend/
  pyproject.toml   .env.example
  scripts/fetch_vad.sh
  app/
    config.py                Settings
    types.py                 Word, SttResult, TTS events, ProviderError, interfaces
    main.py                  FastAPI app, /offer
    turn/vad.py              Silero wrapper
    turn/detector.py         speech/silence events
    providers/stt.py  llm.py  tts.py
    pipeline/transcript.py   word buffer
    pipeline/chunker.py      clause cutting
    pipeline/history.py      conversation and truncation
    pipeline/reply.py        one draft or spoken reply
    pipeline/session.py      turn controller
    telemetry/turn_log.py    marks, stages, JSONL
    transport/playback.py    outgoing audio track
    transport/peer.py        WebRTC connection
  tests/
frontend/src/
  transport/connection.ts  events.ts
  audio/responseTimer.ts  useResponseTimer.ts
  state/session.ts  stats.ts
  components/Controls.tsx  Transcript.tsx  LatencyPanel.tsx
  App.tsx
```

---

### Task 1: Backend scaffold and settings

**Files:**
- Create: `.gitignore`, `backend/pyproject.toml`, `backend/.env.example`, `backend/scripts/fetch_vad.sh`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/types.py`
- Test: `backend/tests/test_config.py`

**Interfaces (produces):**

```python
# config.py
class Settings(BaseSettings):   # reads backend/.env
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

def load_settings(env_file: str | None = ".env") -> Settings  # raises SystemExit naming every missing variable
```

```python
# types.py
@dataclass(frozen=True)
class Word: text: str; start: float; end: float      # seconds
@dataclass(frozen=True)
class SttResult: words: list[Word]; is_final: bool; from_finalize: bool
@dataclass(frozen=True)
class AudioChunk: pcm: bytes                          # 48 kHz mono s16
@dataclass(frozen=True)
class WordTimes: words: list[Word]                    # relative to this context's first sample
@dataclass(frozen=True)
class TtsDone: pass

class ProviderError(Exception):
    def __init__(self, stage: str, message: str, retry_after: float | None = None)

class Stt(Protocol):
    async def send_audio(self, pcm16k: bytes) -> None
    async def finalize(self) -> None
    def events(self) -> AsyncIterator[SttResult]
    async def close(self) -> None
class Llm(Protocol):
    def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]
class TtsStream(Protocol):
    async def send(self, text: str, last: bool) -> None
    def events(self) -> AsyncIterator[AudioChunk | WordTimes | TtsDone]
    async def cancel(self) -> None
class Tts(Protocol):
    async def open(self) -> TtsStream
    async def close(self) -> None
```

- [ ] **Step 1: Write the failing tests**

```python
KEYS = ("DEEPGRAM_API_KEY", "GROQ_API_KEY", "CARTESIA_API_KEY")

def test_missing_keys_are_named(monkeypatch):
    for k in KEYS: monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit) as e: load_settings(env_file=None)
    assert all(k in str(e.value) for k in KEYS)

def test_defaults(monkeypatch):
    for k in KEYS: monkeypatch.setenv(k, "x")
    s = load_settings(env_file=None)
    assert (s.draft_silence_ms, s.end_silence_ms, s.barge_in_ms) == (150, 300, 180)
    assert s.llm_model == "openai/gpt-oss-20b"
```

- [ ] **Step 2:** Create `pyproject.toml` (with `asyncio_mode = "auto"`), then run `cd backend && uv sync && uv run pytest tests/test_config.py -v`. Expected: FAIL, `app.config` not found.
- [ ] **Step 3:** Implement `config.py` and `types.py`. `.env.example` lists the three key names with empty values. `.gitignore` covers `.env`, `logs/`, `backend/models/`, `.venv/`, `node_modules/`, `dist/`. `fetch_vad.sh` downloads `https://raw.githubusercontent.com/snakers4/silero-vad/v6.3/src/silero_vad/data/silero_vad.onnx` to `backend/models/silero_vad.onnx`.
- [ ] **Step 4:** Run the tests (PASS), run `bash scripts/fetch_vad.sh`, expect a 2,204,103-byte file. Run `git status --porcelain` and confirm no `.env` or model file is listed.
- [ ] **Step 5:** Hand over: `chore: scaffold backend and settings`.

### Task 2: Voice detection and turn events

**Files:** Create `backend/app/turn/{vad,detector}.py`. Test `backend/tests/test_detector.py`, `test_vad.py`.

**Interfaces (produces):**

```python
class SileroVad:
    def __init__(self, model_path: str)
    def probability(self, frame: np.ndarray) -> float   # exactly 512 int16 samples at 16 kHz
    def reset(self) -> None

class Event(Enum): SPEECH_START, SUSTAINED, DRAFT_SILENCE, SPEECH_RESUMED, END_OF_TURN, NOISE

class TurnDetector:
    FRAME_MS = 32
    def __init__(self, draft_silence_ms: int, end_silence_ms: int, barge_in_ms: int, min_speech_ms: int = 96)
    def feed(self, probability: float) -> list[Event]
```

Rules: speech starts at probability ≥ 0.5 and continues while ≥ 0.35. Millisecond thresholds round up to whole frames. `SPEECH_START` after `min_speech_ms` of continuous speech. `SUSTAINED` once per unbroken speech run at `barge_in_ms`. A shorter run followed by `end_silence_ms` of silence emits `NOISE`. After `SPEECH_START`: `DRAFT_SILENCE` at the draft threshold, `SPEECH_RESUMED` if speech returns after it, `END_OF_TURN` at the end threshold, then reset.

ONNX call: inputs `input` float32 `[1, 576]` (previous 64 samples + 512 new, scaled to ±1), `state` float32 `[2, 1, 128]`, `sr` int64 scalar; outputs probability and new state.

- [ ] **Step 1: Write the failing tests**

```python
def run(d, *spans):   # spans: (probability, frames)
    return [e for p, n in spans for _ in range(n) for e in d.feed(p)]
def det(): return TurnDetector(150, 300, 180)

def test_full_turn():
    assert run(det(), (0.9, 10), (0.0, 10)) == [E.SPEECH_START, E.SUSTAINED, E.DRAFT_SILENCE, E.END_OF_TURN]
def test_pause_then_resume():
    assert run(det(), (0.9, 10), (0.0, 6), (0.9, 3)) == [E.SPEECH_START, E.SUSTAINED, E.DRAFT_SILENCE, E.SPEECH_RESUMED]
def test_short_blip_is_noise():
    assert run(det(), (0.9, 2), (0.0, 10)) == [E.NOISE]
def test_sustained_needs_six_frames():
    assert E.SUSTAINED not in run(det(), (0.9, 5))
    assert E.SUSTAINED in run(det(), (0.9, 6))
def test_vad_on_silence():
    v = SileroVad("models/silero_vad.onnx")
    assert v.probability(np.zeros(512, np.int16)) < 0.1
```

- [ ] **Step 2:** `uv run pytest tests/test_detector.py tests/test_vad.py -v` → FAIL (import).
- [ ] **Step 3:** Implement both, CPU provider, one inter-op and intra-op thread.
- [ ] **Step 4:** Same command → PASS.
- [ ] **Step 5:** Hand over: `feat: add voice detection and turn events`.

### Task 3: Speech-to-text and transcript buffer

**Files:** Create `backend/app/providers/stt.py`, `backend/app/pipeline/transcript.py`. Test `tests/test_stt.py`, `tests/test_transcript.py`.

**Interfaces:**
- Consumes: `Word`, `SttResult`, `Stt`, `ProviderError`.
- Produces:

```python
def parse_result(message: dict) -> SttResult | None    # None for non-"Results"
class DeepgramStt(Stt):
    def __init__(self, api_key: str, model: str, connect=websockets.connect)
class TranscriptBuffer:
    def add(self, result: SttResult) -> None
    def text_since(self, t: float) -> str   # final words plus current interim with end >= t, space-joined
    def clear_before(self, t: float) -> None
```

Wire format: `wss://api.deepgram.com/v1/listen?model=nova-3&encoding=linear16&sample_rate=16000&channels=1&interim_results=true&punctuate=true&endpointing=false`, header `Authorization: Token <key>`. Audio as binary frames; `{"type": "Finalize"}`, `{"type": "CloseStream"}`. Words from `channel.alternatives[0].words[]`, using `punctuated_word` when present.

Word times must stay on the session's clock across reconnects: the adapter adds (samples sent before this connection ÷ 16000) to every word.

- [ ] **Step 1: Write the failing tests**

```python
def test_parse_prefers_punctuated():
    r = parse_result({"type": "Results", "is_final": True, "from_finalize": True, "channel": {"alternatives": [
        {"transcript": "Hi.", "words": [{"word": "hi", "punctuated_word": "Hi.", "start": 1.0, "end": 1.2}]}]}})
    assert r == SttResult([Word("Hi.", 1.0, 1.2)], True, True)

def test_interim_is_replaced_by_final():
    b = TranscriptBuffer()
    b.add(SttResult([Word("hel", 1.0, 1.2)], False, False))
    b.add(SttResult([Word("hello", 1.0, 1.4)], True, False))
    assert b.text_since(0) == "hello"

def test_old_words_excluded():
    b = TranscriptBuffer()
    b.add(SttResult([Word("um", 0.1, 0.3), Word("hi", 2.0, 2.2)], True, False))
    assert b.text_since(1.5) == "hi"

async def test_reconnects_after_socket_closes():
    ...  # fake `connect`: first socket raises ConnectionClosed on its second send
    await stt.send_audio(bytes(32000)); await stt.send_audio(bytes(32000))
    assert connect.calls == 2 and second_socket.sent == [bytes(32000)]
```

Also assert a word at 0.5 s from the second socket is reported at 1.5 s.

- [ ] **Step 2:** `uv run pytest tests/test_stt.py tests/test_transcript.py -v` → FAIL.
- [ ] **Step 3:** Implement. Connect lazily; on closure reconnect once and resend the frame, then raise `ProviderError("stt", ...)`.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Hand over: `feat: add Deepgram streaming adapter`.

### Task 4: Language model and speech synthesis adapters

**Files:** Create `backend/app/providers/{llm,tts}.py`. Test `tests/test_llm.py`, `tests/test_tts.py`.

**Interfaces:**
- Consumes: types from Task 1.
- Produces: `GroqLlm(api_key, model, reasoning_effort, client=None)` implementing `Llm`; `CartesiaTts(api_key, model, voice_id, version, connect=websockets.connect)` implementing `Tts`.

Groq: `AsyncGroq.chat.completions.create(model=..., messages=..., stream=True, reasoning_effort=..., include_reasoning=False)`; yield non-empty `choices[0].delta.content`. Client `max_retries=0`. First token timeout 5 s. HTTP 429 → `ProviderError("llm", "rate limited", retry_after)` from the `retry-after` header.

Cartesia: one shared socket `wss://api.cartesia.ai/tts/websocket?cartesia_version=<v>`, header `X-API-Key`; a reader task routes messages by `context_id`. Request:

```json
{"model_id": "sonic-3.6", "transcript": "Hi there, ", "voice": {"id": "..."},
 "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": 48000},
 "language": "en", "context_id": "<uuid>", "continue": true, "add_timestamps": true, "max_buffer_delay_ms": 0}
```

Responses: `chunk` (`data` base64), `timestamps` (`word_timestamps.{words,start,end}`), `done`, `error` (`title`, `message`). Cancel: `{"context_id": "...", "cancel": true}`. Cancel does not stop audio already being generated, so **drop every later message for a cancelled context**. A context expires 1 s after its last audio; if `send` draws an error for an expired context, continue in a new context and shift its word times by the audio already received. First audio timeout 5 s.

- [ ] **Step 1: Write the failing tests** (fake client and fake socket that record sends and replay scripted messages)

```python
async def test_llm_requests_low_effort_without_reasoning():
    out = [t async for t in llm.stream(MSGS)]
    assert out == ["Hel", "lo"]
    assert fake.kwargs["reasoning_effort"] == "low" and fake.kwargs["include_reasoning"] is False

async def test_llm_429_carries_retry_after():   # fake raises groq.RateLimitError, retry-after: "7"
    assert err.value.retry_after == 7.0

async def test_tts_events():                     # chunk, timestamps, done
    assert events == [AudioChunk(b"\x01\x00"), WordTimes([Word("Hi", 0.0, 0.3)]), TtsDone()]

async def test_tts_late_audio_after_cancel_is_dropped():
    await a.cancel(); b = await tts.open()
    socket.push(chunk(context=a_id)); socket.push(chunk(context=b_id, data=b"\x02\x00"))
    assert await anext(b.events()) == AudioChunk(b"\x02\x00")
    assert socket.sent_json[-1] == {"context_id": a_id, "cancel": True}

async def test_tts_reconnects_after_idle_close():
    socket.close(); await (await tts.open()).send("Hi", True)
    assert connect.calls == 2
```

- [ ] **Step 2:** `uv run pytest tests/test_llm.py tests/test_tts.py -v` → FAIL.
- [ ] **Step 3:** Implement. Groq's documentation pages could not be fetched while planning; the parameters above come from search results, so Task 9's live run is the confirmation.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Hand over: `feat: add Groq and Cartesia adapters`.

### Task 5: Chunker, history and turn timing

**Files:** Create `backend/app/pipeline/{chunker,history}.py`, `backend/app/telemetry/turn_log.py`. Test `tests/test_chunker.py`, `test_history.py`, `test_turn_log.py`.

**Interfaces (produces):**

```python
class ClauseChunker:
    def __init__(self, min_chars: int = 12)
    def push(self, token: str) -> list[str]     # complete clauses, trailing space kept
    def flush(self) -> str | None

def heard_text(words: list[Word], samples_played: int, buffer_ms: int) -> str

SYSTEM_PROMPT: str   # "You are Anima, a companion. Reply in one to three short spoken sentences. No markdown, lists or emoji."
class History:
    def add_user(self, text: str) -> None
    def add_assistant(self, text: str) -> None    # empty text adds nothing
    def pop_user(self) -> str                     # for merging a false turn end
    def messages(self, pending_user: str | None = None) -> list[dict[str, str]]  # system first; does not mutate

class TurnTimer:
    MARKS = ("turn_confirmed", "transcript_final", "llm_first_token", "first_clause", "tts_first_audio", "audio_first_sent")
    def __init__(self, turn_id: int, speech_end: float)        # time.monotonic()
    def mark(self, name: str, at: float | None = None) -> None # first call wins
    def stages(self) -> dict[str, int]                         # ms after speech_end
class TurnLog:
    def __init__(self, path: str)
    async def write(self, record: dict) -> None                # one JSON line, off the event loop
```

- [ ] **Step 1: Write the failing tests**

```python
def test_cuts_at_clause_boundary():
    c = ClauseChunker()
    assert c.push("Well hello there, ") == ["Well hello there, "]
    assert c.push("it costs 3.") == []
    assert c.push("5 dollars. Ok") == ["it costs 3.5 dollars. "]
    assert c.flush() == "Ok"

def test_tiny_clause_waits():
    assert ClauseChunker().push("Oh, ") == []

def test_heard_text_subtracts_buffer():
    w = [Word("one", 0, .4), Word("two", .4, .8), Word("three", .8, 1.2)]
    assert heard_text(w, 48000, 100) == "one two"      # 1.0 s sent, 0.9 s heard
    assert heard_text(w, 0, 100) == ""

def test_history_pending_is_not_stored():
    h = History()
    assert h.messages("hi")[-1] == {"role": "user", "content": "hi"} and len(h.messages()) == 1

def test_stages_ms_after_speech_end():
    t = TurnTimer(1, speech_end=10.0); t.mark("turn_confirmed", 10.3); t.mark("turn_confirmed", 11.0)
    assert t.stages() == {"turn_confirmed": 300}
```

- [ ] **Step 2:** `uv run pytest tests/test_chunker.py tests/test_history.py tests/test_turn_log.py -v` → FAIL.
- [ ] **Step 3:** Implement. A boundary is one of `. ! ? ; : ,` followed by whitespace.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Hand over: `feat: add clause chunking, history and turn timing`.

### Task 6: Reply and session controller

**Files:** Create `backend/app/pipeline/{reply,session}.py`. Test `tests/fakes.py`, `tests/test_session.py`.

**Interfaces:**
- Consumes: everything from Tasks 1–5. The VAD is injected, so tests script probabilities.
- Produces:

```python
class Playback(Protocol):                     # implemented in Task 7
    samples_played: int
    def start_reply(self) -> None             # resets samples_played
    def enqueue(self, pcm: bytes) -> None
    def finish_reply(self) -> None
    def flush(self) -> None
    async def drained(self) -> None
    on_first_audio: Callable[[], None] | None

class Reply:                                  # LLM → chunker → TTS; holds audio until released
    def __init__(self, llm, tts, messages, timer: TurnTimer | None)
    user_text: str
    words: list[Word]
    full_text: str
    def start(self) -> None
    def release(self, playback: Playback) -> None
    async def wait(self) -> None
    async def cancel(self) -> None

class Session:
    def __init__(self, settings, vad, stt, llm, tts, playback, send: Callable[[dict], None], log: TurnLog)
    async def feed_audio(self, pcm16k: bytes) -> None   # any length; framed to 512 samples internally
    async def client_message(self, message: dict) -> None
    async def run(self) -> None                          # consumes stt.events()
    async def close(self) -> None
```

Data-channel messages, server → browser:

```text
{"type":"state","value":"listening"|"thinking"|"speaking"}
{"type":"transcript","role":"user"|"assistant","turn_id":int,"text":str,"final":bool,"interrupted":bool}
{"type":"timings","turn_id":int,"stages":{...},"false_turn_ends":int,"turns":int}
{"type":"error","stage":"stt"|"llm"|"tts","message":str}
```
Browser → server: `{"type":"client_timing","turn_id":int,"response_ms":int}`.

Controller rules (`feed_audio` must never await a provider reply; finalizing and replying run as tasks):

- While the reply is being spoken or awaited (state `speaking` or `thinking`), nothing happens until `SUSTAINED`: a sound that ends before it starts no draft and no turn.
- `SPEECH_START` while listening: remember turn start = stream time of the first speech frame − 0.3 s.
- `DRAFT_SILENCE`: if drafts are enabled and not backed off, call `stt.finalize()`, wait up to 1 s for `from_finalize`, start a `Reply` with `history.messages(text)` if the text is non-empty.
- `SPEECH_RESUMED`: cancel the draft.
- `END_OF_TURN`: ensure a final transcript. Empty → back to listening, nothing recorded. Otherwise add the user turn, reuse the draft if its `user_text` equals the text, else start a new `Reply`; `release` it.
- `SUSTAINED` while speaking (audio has started): flush playback, cancel the reply, add `heard_text(...)` to history, send the assistant transcript with `interrupted: true`.
- `SUSTAINED` while thinking (confirmed, nothing audible): cancel the reply, `pop_user()`, and prefix that text to the next turn.
- A `SPEECH_START` within 1000 ms after `END_OF_TURN` counts one false turn end.
- Reply completes: after `playback.drained()`, add the full text to history, send state `listening`, send `timings`.
- The turn record is logged once, when `client_timing` arrives or the next turn starts: stages, `response_ms`, `interrupted`, `false_end`, `draft_used`.
- `ProviderError`: cancel the reply, flush, send `error`, return to listening. With `retry_after`, disable drafts for 60 s and hold the next model call until `retry_after` has passed.

- [ ] **Step 1: Write the fakes** (`FakeVad` returning a scripted probability list, `FakeStt` that emits a queued final result on `finalize`, `FakeLlm`, `FakeTts`, `FakePlayback`), plus helpers `speak(frames)` and `silence(frames)`.
- [ ] **Step 2: Write the failing tests**

```python
async def test_turn_reuses_draft():
    await say(s, "hello")                # speak(10), silence(10)
    assert len(llm.calls) == 1 and playback.audio and history_roles(s) == ["user", "assistant"]

async def test_audio_is_held_until_end_of_turn():
    stt.queue("hello"); await s.speak(10); await s.silence(6)
    assert llm.calls and playback.audio == b""

async def test_resume_discards_draft():
    ...  # speak, silence(6), speak(10), silence(10)
    assert first_reply_cancelled and len(llm.calls) == 2

async def test_barge_in_keeps_only_heard_words():
    ...  # words one(0-.4) two(.4-.8) three(.8-1.2); playback.samples_played = 48000; await s.speak(6)
    assert playback.flushed and last_message(s)["content"] == "one two"

async def test_short_sound_does_not_interrupt():     # speak(4) while speaking
    assert not playback.flushed

async def test_resume_before_audio_merges():
    ...  # LLM stalled; say "I want", then say "a coffee" 200 ms later
    assert llm.calls[-1][-1]["content"] == "I want a coffee" and history_roles(s).count("user") == 1
    assert sent_timings[-1]["false_turn_ends"] == 1

async def test_noise_without_words():
    stt.queue(""); await s.speak(10); await s.silence(10)
    assert llm.calls == [] and len(s.history.messages()) == 1

async def test_late_tts_audio_after_barge_in_is_not_played():
    tts.streams[0].emit(AudioChunk(b"\x01\x00")); assert playback.audio_after_flush == b""

async def test_llm_error_keeps_session_alive():
    llm.fail_once(ProviderError("llm", "rate limited", 0)); await say(s, "hi")
    assert {"type": "error", "stage": "llm", "message": "rate limited"} in sent
    await say(s, "again"); assert playback.audio

async def test_drafts_off():                          # draft_enabled=False
    stt.queue("hello"); await s.speak(10); await s.silence(6); assert llm.calls == []
```

Also one test on recorded audio with the real `SileroVad` and fake providers. Make the fixture with `say -o tests/fixtures/hello.wav --data-format=LEI16@16000 "Hello there, how are you today"`:

```python
async def test_recorded_speech_makes_one_turn():
    stt.queue("hello there")
    await s.feed_audio(read_wav("tests/fixtures/hello.wav") + bytes(32000))   # 1 s of trailing silence
    await settle()
    assert history_roles(s) == ["user", "assistant"]
```

- [ ] **Step 3:** `uv run pytest tests/test_session.py -v` → FAIL.
- [ ] **Step 4:** Implement `reply.py`, then `session.py`. Send each clause with `last=False`; end with the chunker's remainder (or `""`) and `last=True`.
- [ ] **Step 5:** `uv run pytest -v` → all PASS.
- [ ] **Step 6:** Hand over: `feat: add turn controller with drafts and barge-in`.

### Task 7: WebRTC transport and server

**Files:** Create `backend/app/transport/{playback,peer}.py`, `backend/app/main.py`. Test `tests/test_playback.py`, `tests/test_peer.py`.

**Interfaces:**
- Consumes: `Session`, `Playback`, `load_settings`.
- Produces: `PlaybackTrack(aiortc.MediaStreamTrack)` implementing `Playback`; `PeerManager(make_session).offer(sdp: str, type: str) -> dict`; `POST /offer` taking and returning `{"sdp","type"}`.

`recv()` returns 20 ms frames (960 samples, s16 mono, `time_base 1/48000`), paced to real time, silence when empty; only real samples count in `samples_played`. Incoming frames are resampled with `av.AudioResampler("s16", "mono", 16000)`. The browser creates the data channel `events`.

- [ ] **Step 1: Write the failing tests**

```python
async def test_silence_when_empty():
    f = await track.recv(); assert f.samples == 960 and not f.to_ndarray().any() and track.samples_played == 0
async def test_counts_only_real_audio_and_flush_drops_rest():
    track.start_reply(); track.enqueue(b"\x01\x00" * 2000); await track.recv()
    assert track.samples_played == 960
    track.flush(); assert not (await track.recv()).to_ndarray().any()
async def test_new_offer_closes_previous_session():
    await mgr.offer(sdp1, "offer"); await mgr.offer(sdp2, "offer")   # offers built with a local RTCPeerConnection
    assert sessions[0].closed and not sessions[1].closed
```

- [ ] **Step 2:** `uv run pytest tests/test_playback.py tests/test_peer.py -v` → FAIL.
- [ ] **Step 3:** Implement. A failed or closed connection closes its session.
- [ ] **Step 4:** → PASS. Then `uv run uvicorn app.main:app --port 8000`: with keys unset it exits naming them.
- [ ] **Step 5:** Hand over: `feat: serve conversations over WebRTC`.

### Task 8: Browser app and latency display

**Files:** Create the `frontend/` tree above (Vite `react-ts` template, Tailwind, Vitest; Vite proxies `/offer` to `localhost:8000`). Test `src/audio/responseTimer.test.ts`, `src/state/{session,stats}.test.ts`.

**Interfaces:**
- Consumes: the data-channel messages in Task 6.
- Produces:

```ts
class ResponseTimer { constructor(threshold?: number /* 0.01 RMS */); 
  push(tMs: number, micRms: number, remoteRms: number): number | null }  // ms from last loud mic sample to reply onset
function percentile(values: number[], p: number): number | null           // nearest rank
function sessionReducer(state: SessionState, message: ServerMessage): SessionState
function connect(handlers): Promise<{ send(m: ClientMessage): void; close(): void; mic: MediaStream; remote: MediaStream }>
```

`getUserMedia` uses `echoCancellation`, `noiseSuppression` and `autoGainControl`. The remote stream plays through an `<audio autoplay>` element (Chrome needs that before Web Audio can read it). Both streams get an `AnalyserNode` sampled every 10 ms. When the timer yields a number, attach it to the latest turn and send `client_timing`; ignore one with no turn awaiting it.

Screen: start/stop, state badge, transcript with "interrupted" marks, latency panel (headline, median, p95, turn count, false turn ends, and a timeline bar per stage drawn from zero, not stacked). Panel caption: "Measured in the browser. Excludes microphone and speaker hardware delay." Errors show as a banner; a dropped connection shows Reconnect; denied microphone shows "Microphone access is blocked. Allow it in the browser and press Start."

- [ ] **Step 1: Write the failing tests**

```ts
it('measures quiet mic to reply onset', () => {
  const t = new ResponseTimer();
  t.push(0, 0.2, 0); t.push(100, 0.2, 0); t.push(400, 0, 0);
  expect(t.push(850, 0, 0.1)).toBe(750);
  expect(t.push(860, 0, 0.1)).toBeNull();
});
it('ignores a reply with no speech before it', () => expect(new ResponseTimer().push(5, 0, 0.1)).toBeNull());
it('percentile', () => {
  expect(percentile([100, 200, 300, 400], 50)).toBe(200);
  expect(percentile([100, 200, 300, 400], 95)).toBe(400);
  expect(percentile([], 50)).toBeNull();
});
it('updates a transcript line in place', () => {
  const s = [msg('hel', false), msg('hello', true)].reduce(sessionReducer, initial);
  expect(s.lines.map(l => l.text)).toEqual(['hello']);
});
```

- [ ] **Step 2:** `cd frontend && npx vitest run` → FAIL.
- [ ] **Step 3:** Implement logic, then components.
- [ ] **Step 4:** `npx vitest run && npm run build` → PASS.
- [ ] **Step 5:** Hand over: `feat: add browser client and latency display`.

### Task 9: Live check, tuning and README

**Files:** Modify `README.md`. Needs the user's three keys in `backend/.env` and a person at the microphone.

- [ ] **Step 1:** Run both servers. In Chrome, hold a ten-turn conversation on headphones. Fix any provider mismatch with a failing test first.
- [ ] **Step 2:** On speakers, confirm Anima does not interrupt herself.
- [ ] **Step 3:** Interrupt mid-reply: audio stops within about 300 ms, and "what did you just say?" reveals nothing unheard.
- [ ] **Step 4:** Record median, p95 and false turn ends from about ten turns with drafts on, and again with `DRAFT_ENABLED=false`. If false turn ends are frequent, raise `END_SILENCE_MS` even at the cost of the 800 ms target.
- [ ] **Step 5:** Write the README: what it is, setup (`uv sync`, `fetch_vad.sh`, `.env`, two run commands), tests, how latency is measured, and only the numbers actually measured, with their turn count and network conditions.
- [ ] **Step 6:** `cd backend && uv run pytest` and `cd frontend && npx vitest run` → PASS. Hand over: `docs: add README with measured latency`.
