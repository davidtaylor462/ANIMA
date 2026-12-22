# ANIMA

A voice companion you can interrupt. A full-duplex voice loop in the browser with smarter turn-taking, a mood that shapes the replies, memory across conversations, an animated face you can replace with your own portrait, and a live, honest latency display.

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
- **Memory.** Facts about you and things that happened are kept between conversations, and the ones related to what you are saying are added to the prompt. See below.
- **Face.** An avatar whose mouth follows her voice, which blinks, nods and shows her mood. See below.
- **Take-back.** If you resume before any reply is audible, you get one answer to the whole sentence.

## Run it

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24, and API keys for Deepgram, Groq and Cartesia.

```bash
cd backend
uv sync
bash scripts/fetch_vad.sh         # downloads the voice detection model
bash scripts/fetch_smart_turn.sh  # downloads the end-of-turn model
bash scripts/fetch_embedder.sh    # downloads the memory search model
cp .env.example .env           # then fill in the three keys
uv run uvicorn app.main:app --port 8000
```

```bash
cd frontend
npm install
bash scripts/fetch_face.sh        # face models, for the camera and Character Forge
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

## Memory

While you speak, your words are compared with what is remembered, using a small model on the server ([all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), Apache-2.0). Up to three related memories go into the reply's prompt, with how long ago they were learned. The latency panel shows the time this added. Every four of your turns, and when the conversation ends, one request to the language model turns what you said into new or updated memories. An event can carry a question ("how did the interview go?") that is asked once, at the start of a later conversation.

**What is stored and where.** Short sentences about you, their search vectors and the affinity value, in `backend/data/memory.db`: a plain file, not encrypted, ignored by git. Raw transcripts are not written there. The extraction request sends your recent words to Groq. It is told never to keep passwords or card and ID numbers, and anything that looks like one is also dropped before saving.

**Deleting.** The memory panel deletes one memory or all of them. Deleting also forgets the current conversation so far, so Anima cannot repeat or save it again; if you say it again, it is remembered again. Delete all resets affinity.

**Before hosting it anywhere shared, set `MEMORY_ENABLED=false`.** There are no accounts: everyone who connects would share, see and be able to delete the same memories.

### Memory: live checklist

Not yet verified with the real services.

1. Say you have a dog called Milo, stop, start again, and ask about your pet in other words.
2. Say you have an interview tomorrow. The next day, she should ask how it went, once.
3. Delete a memory, then ask about it.
4. Compare median response times with `MEMORY_ENABLED=false`.

## The face and Character Forge

The avatar is a picture stretched over a mesh and drawn with WebGL, entirely in the browser. The mouth follows the loudness and tone of the audio being played, so it is not exact lip sync. The default face is an original drawing made in code.

**Character Forge** takes a JPEG or PNG portrait, finds the face, levels and crops it, removes the background and animates it. Use a front-facing picture with open eyes and a closed mouth. The picture is processed and stored in your browser (one custom face) and neither it nor the face measurements leave your machine. The face library (MediaPipe) does send Google a small usage report, without picture data, when it runs. **Use the default face** removes it. Only upload pictures of yourself or of invented characters.

If background removal is not available or would cut into the face, the portrait is shown in a soft oval.

### Face: live checklist

Not yet verified with a real voice or a real photograph.

1. Talk to her. The mouth should move with her voice and close when you interrupt.
2. Say something kind, then something hurtful. The face should change.
3. Upload a photo of yourself. Check the mouth, the eyes and the edge of the hair.

## Live moments

Sometimes, or when you ask to see one, Anima sends a 6-second silent clip: rain at a window, a sunset, a starry night, confetti or snow, with her face and a short caption. The request that rates her mood also decides this, so there is no extra model call and her voice does not wait. Unasked clips come at most once every 3 minutes. The clip is drawn and recorded in your browser, kept until you reload (up to five) and never uploaded. These are animations, not AI-generated video. `MOMENTS_ENABLED=false` turns them off, and so does turning the emotion system off.

### Moments: live checklist

Not yet verified with the real services.

1. Ask to be shown a sunset. A clip should appear, and her reply should say it is coming.
2. Chat for a while. Unasked clips should be rare and suit what you said.

## Limits

Localhost only, English only, one conversation at a time. Whether a listening sound or Anima's own voice is picked up on speakers depends on the browser's echo cancellation and is not yet checked. Stop words are English and matched anywhere in what you say over her. Memory search matches meaning only roughly: in a spot check, "satay sauce" did not reach a stored peanut allergy. There are no accounts, and memories cannot be edited, only deleted. The face is flat: it cannot turn, and teeth are not drawn. Clips are silent and come from five fixed scenes.
