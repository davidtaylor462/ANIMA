# ANIMA

A voice companion you can interrupt. Phases 1 to 3: a full-duplex voice loop in the browser with smarter turn-taking, a mood that shapes the replies, and a live, honest latency display.

```text
browser ⇄ WebRTC ⇄ Python server
  mic ───────────▶ Silero VAD ─▶ turn detector ─┐
                   Deepgram (speech to text) ───┤ session controller
  speaker ◀─────── Cartesia (speech) ◀─ Groq (model)
```

- **Early drafts.** After 150 ms of silence the reply is already being generated; it is released only once the turn is confirmed, and discarded if you carry on.
- **Smart Turn.** A local model ([Smart Turn v3.2](https://github.com/pipecat-ai/smart-turn), BSD-2) judges from the audio whether you have finished: yes confirms at 200 ms of silence, no waits up to 1000 ms. Without it the wait is 300 ms.
- **Barge-in with manners.** At 180 ms of your voice Anima lowers hers. "Stop", "wait" or "hold on" silence her; "mhm" or "yeah" let her carry on, as does a cough; other words, or more than 1 s of speech, take the turn. History keeps only the words you heard.
- **Listening sounds.** After 4 s of talking, a mid-thought pause may get a quiet "mm-hmm".
- **Cutting in.** After 30 s without a finished-sounding pause she interjects once; only a stop word stops her then.
- **Mood.** Pleasure, arousal, dominance and affinity react fast and take about 30 s to get half-way back. Your words (rated by a second model, beside the reply), your loudness and pitch, and, if you switch it on, your facial expression move it. It colours the wording, the voice (emotion and speed) and how soon she cuts in. The words rating applies from the next reply.
- **Take-back.** If you resume before any reply is audible, you get one answer to the whole sentence.

## Run it

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24, and API keys for Deepgram, Groq and Cartesia.

```bash
cd backend
uv sync
bash scripts/fetch_vad.sh         # downloads the voice detection model
bash scripts/fetch_smart_turn.sh  # downloads the end-of-turn model
cp .env.example .env           # then fill in the three keys
uv run uvicorn app.main:app --port 8000
```

```bash
cd frontend
npm install
bash scripts/fetch_face.sh        # face tracking files, only needed for the camera
npm run dev                    # open http://localhost:5173 in Chrome
```

Settings such as `SMART_TURN_ENABLED`, `CUT_IN_ENABLED`, `END_SILENCE_MS` or `LLM_MODEL` can be set in `backend/.env`; see [config.py](backend/app/config.py).

## Tests

```bash
cd backend && uv run pytest
cd frontend && npx vitest run
```

They use fake providers and no network.

## How latency is measured

The headline number is taken in the browser on one clock: from the last moment the microphone was loud to the first moment reply audio is audible to the page. It includes the wait to confirm you stopped talking. It excludes microphone and speaker hardware delay. The server's stage breakdown is measured from your last speech frame; stages overlap, so they do not add up. Each turn is written to `backend/logs/turns.jsonl`.

**Measured results with the real providers: not yet measured.**

A **false turn end** is you resuming within 1.3 s of the end of your speech after the turn was confirmed. Set `SMART_TURN_ENABLED=false` to compare with silence alone.

To check Smart Turn on your own voice, put 16 kHz mono WAV files in `recordings/finished/` and `recordings/unfinished/`, then:

```bash
cd backend && uv run python scripts/score_recordings.py ../recordings
```

## Mood: live checklist

Not yet verified with the real services. With the server running:

1. Say something kind, then something hurtful. Pleasure should fall by the next reply and still be less than half recovered 20 s later. A kind sentence should not undo it at once.
2. Listen for the difference between a cheerful and a low reply. If there is none, set `TTS_VOICE_ID` to an emotive Cartesia voice. Check the log for errors about `excited`.
3. Switch the camera on, smile, then frown. The panel should move.
4. Speak louder and higher than usual for a few sentences, then quietly. Arousal should move a little; the browser's automatic gain control dampens loudness.
5. Check the server log for failed mood ratings (`RATING_MODEL`).
6. Repeat a conversation with `EMOTION_ENABLED=false` and compare median response times.

Your camera picture never leaves the browser; two numbers per half second do.

## Limits

Localhost only, English only, one conversation at a time. Whether a listening sound or Anima's own voice is picked up on speakers depends on the browser's echo cancellation and is not yet checked. Stop words are English and matched anywhere in what you say over her.
