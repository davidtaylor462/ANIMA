# ANIMA Phase 1: full-duplex voice loop with latency display

Date: 2026-12-21. Status: awaiting approval.

Items marked **(my call)** were chosen by the author, not decided in discussion.

## Intent

ANIMA is a portfolio project for a job application to a bootstrapped AI startup: a working live demo, a video walkthrough and a clean repository showing real engineering on voice latency, interruption, emotion, memory and avatars. It is built in five phases. This document covers Phase 1 only: you talk, the AI answers aloud, you can cut it off, and the screen shows where the time went.

Later phases, not designed here: (2) smarter turn-taking and AI-initiated interruption, (3) emotion control and webcam input, (4) memory and inspector, (5) image-to-3D avatar and video.

## Goals

- A spoken conversation in the browser that is open-mic the whole time (no push-to-talk).
- Barge-in: speaking over the AI stops it, and its memory of the reply holds only what you heard.
- A live latency display with honest numbers.
- Median response time under 800 ms first, then tune toward 500 ms. Response time runs from the moment you stop talking to the moment the reply is audible in the browser, including the wait to confirm you stopped.

## Non-goals

- Smart Turn, backchannels, AI interrupting you, emotion, memory across sessions, avatar, video.
- Public hosting, accounts, more than one conversation at a time **(my call)**. Phase 1 runs on localhost. Hosting a WebRTC server needs its own decision before the live demo.
- Languages other than English **(my call)**.

## Anti-goals

- A latency number that leaves out the end-of-speech wait, or quotes a best case as typical.
- A demo that is mostly a framework's work.
- Blocking calls on the audio path, or mocked core logic.

## Constraints

- Development machine: Apple M2 Pro, 16 GB, no NVIDIA GPU. Speech-to-text, language model and text-to-speech are hosted APIs.
- The author supplies Deepgram, Groq and Cartesia keys in `backend/.env`, which git ignores. `backend/.env.example` lists the names.
- Git: no commits, pushes or branch changes by the builder. Stay on `main`. The builder hands over commit messages.

- Assume free provider tiers **(my call)**. The early draft in step 3 of the flow adds requests that are thrown away, so handle rate limits with a visible message and backoff, test against fakes, and keep live benchmark runs short. If limits bite, turn the early draft off.
- When speed and not cutting the speaker off conflict, not cutting them off wins **(my call)**: lengthen the silence wait even if the 800 ms target is missed.

## Approaches

| Approach | Gain | Cost |
|---|---|---|
| Own asyncio pipeline + WebRTC | Interruption and latency work is visibly ours; dependable browser echo cancellation | More setup |
| Pipecat | Fastest to a demo | The hard parts belong to the library |
| Own pipeline + WebSockets | Simplest | Stalls on poor networks; the AI may hear itself and interrupt itself |

**Chosen: own pipeline + WebRTC.**

For end-of-turn detection, Deepgram Flux (which decides turn ends itself) was set aside **(my call)** in favour of plain streaming transcription (Nova-3) with our own detector, because turn-taking is what the project is meant to demonstrate.

## Design

### Stack

- Backend: Python 3.12, `uv`, FastAPI, asyncio, `aiortc`.
- Frontend: React, Vite, TypeScript, Tailwind **(my call: no server rendering needed)**.
- Speech detection: Silero VAD, run locally.
- Speech-to-text: Deepgram Nova-3 streaming.
- Language model: Groq, `openai/gpt-oss-20b` at low reasoning effort **(my call: fastest production option)**. Groq retired the Llama 3.3 70B model named in the original brief from its free and developer tiers.
- Text-to-speech: Cartesia Sonic (`sonic-3.6`) over WebSocket, with word timestamps.

Model names and voice are configuration. Check them against the providers' current documentation before coding the adapters.

### Layout

```text
backend/
  app/
    main.py  config.py
    transport/    # WebRTC signalling, audio tracks, data channel
    pipeline/     # session, turn controller, clause chunker
    turn/         # VAD, end-of-turn, barge-in
    providers/    # stt, llm, tts: one interface each
    telemetry/    # timestamps and per-turn summary
  tests/
frontend/src/
  audio/  transport/  components/  state/
```

### Flow

1. The browser captures the mic with echo cancellation and noise suppression and connects by WebRTC (offer/answer over one HTTP endpoint). A data channel carries transcripts, state and timings.
2. The server resamples incoming audio to 16 kHz and feeds it to the VAD and to Deepgram continuously.
3. After a short silence (default 150 ms) the server starts the language model and speech synthesis on the transcript so far, holding the audio.
4. After the full silence (default 300 ms) the turn is confirmed and the held audio is released. If you resume speaking first, the draft is cancelled and discarded. **(my call: hides processing time inside the wait; a setting turns it off so the gain can be measured)**
5. Model output is cut at the first clause boundary and streamed into synthesis, then continues clause by clause.

Both silence values are settings to tune.

### Barge-in

While the AI is speaking, 180 ms of continuous detected speech stops it: drop queued outgoing audio, cancel the model and synthesis streams, and cut the assistant's history entry to the words already played, using word timestamps against audio actually sent, less an allowance for browser buffering. Shorter sounds are ignored. Your speech then starts a normal turn, including the audio from before the 180 ms mark.

Known limit until Phase 2: a long cough or noise also stops the AI, and it stays stopped.

### Latency display

- Headline: response time measured in the browser on one clock, from mic going quiet to reply audio arriving. It excludes microphone and speaker hardware delay, and says so.
- Breakdown from the server: end-of-turn wait, transcript final, model first token, first clause, synthesis first audio, first audio sent. Overlapping stages are drawn on a timeline, not added up.
- Median and 95th percentile across the session.
- Turns are logged to a local JSON Lines file, so published numbers can be reproduced.

### Screen

One page: start/stop button, state (listening, thinking, speaking), live transcript of both sides with interrupted replies marked, and the latency display. Dark theme.

### Persona and history

A short system prompt: a companion called Anima that speaks in one to three spoken-style sentences with no markdown **(my call)**. History lives in server memory for the session.

### Failures

A missing key stops the server at startup with the variable's name. A provider error or timeout mid-turn drops that turn, shows the reason on screen and keeps the session alive. A lost connection shows a reconnect button.

## Testing

- Unit tests for end-of-turn, barge-in, clause chunking, history truncation and timing summaries.
- Pipeline tests that play recorded audio through fake providers, with no network.
- Manual check with real keys, on headphones and on speakers.

## Done when

1. A ten-turn conversation works on localhost in Chrome.
2. Interrupting mid-reply goes silent within about 300 ms of starting to speak, and the next answer shows no knowledge of the unheard words.
3. On speakers, the AI does not interrupt itself.
4. The display shows a measured median and 95th percentile. 800 ms is the target; if it is missed, the breakdown shows which stage is responsible and the result is reported as is.
5. The number of false turn ends (you resume just after a turn was confirmed) is logged and reported next to the response time.
6. Tests pass and the README explains how to run it.

## Left to the builder

Internal class design, message formats, resampling library, component structure and visual styling.
