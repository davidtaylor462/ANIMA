# ANIMA

A voice companion you can interrupt. Phase 1: a full-duplex voice loop in the browser with a live, honest latency display.

```text
browser ⇄ WebRTC ⇄ Python server
  mic ───────────▶ Silero VAD ─▶ turn detector ─┐
                   Deepgram (speech to text) ───┤ session controller
  speaker ◀─────── Cartesia (speech) ◀─ Groq (model)
```

- **Early drafts.** After 150 ms of silence the reply is already being generated; it is released only once 300 ms confirms you stopped, and discarded if you carry on.
- **Barge-in.** 180 ms of speech stops the reply, and its history keeps only the words you actually heard.
- **Take-back.** If you resume before any reply is audible, you get one answer to the whole sentence.

## Run it

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24, and API keys for Deepgram, Groq and Cartesia.

```bash
cd backend
uv sync
bash scripts/fetch_vad.sh      # downloads the voice detection model
cp .env.example .env           # then fill in the three keys
uv run uvicorn app.main:app --port 8000
```

```bash
cd frontend
npm install
npm run dev                    # open http://localhost:5173 in Chrome
```

Settings such as `END_SILENCE_MS`, `DRAFT_ENABLED` or `LLM_MODEL` can be set in `backend/.env`; see [config.py](backend/app/config.py).

## Tests

```bash
cd backend && uv run pytest
cd frontend && npx vitest run
```

They use fake providers and no network.

## How latency is measured

The headline number is taken in the browser on one clock: from the last moment the microphone was loud to the first moment reply audio is audible to the page. It includes the wait to confirm you stopped talking. It excludes microphone and speaker hardware delay. The server's stage breakdown is measured from your last speech frame; stages overlap, so they do not add up. Each turn is written to `backend/logs/turns.jsonl`.

**Measured results with the real providers: not yet measured.**

## Limits

Localhost only, English only, one conversation at a time. A long cough or other noise also stops a reply.
