# Phase 2 Smarter Turn-Taking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Smart Turn end-of-turn decisions, ducking with stop/listening words, "mm-hmm" sounds, a deliberate cut-in, and a turn panel.

**Architecture:** New units (scorer, word rules, playback gain and clips) are pure and tested alone; `Session` wires them. Every new behaviour has a setting, and with Smart Turn off or unavailable Phase 1's 300 ms applies.

**Tech Stack:** as Phase 1, plus Smart Turn v3.2 CPU ONNX (BSD-2) and Pipecat's numpy log-mel extractor.

**Spec:** docs/superpowers/specs/2026-12-21-phase-2-turn-taking-design.md

## Global Constraints

- No commits, pushes or branch changes. The user commits.
- Nothing blocking on the audio path: model scoring runs in a thread with a 100 ms timeout.
- finished 200 ms, unfinished 1000 ms, fallback 300 ms; duck at 180 ms; no-words 600 ms; long speech 1 s; mm-hmm after 4 s, every 6 s at most; cut in after 30 s; false end = resume within 1.3 s of end of speech.
- Stop words: stop, wait, hold on. Listening words: mhm, mm-hmm, yeah, okay, right, uh-huh. Both are settings.

## Review Focus

1. A stop-only utterance ("stop", "wait") silences her and gets no spoken answer.
2. The reply finishing while she is ducked: no stuck gain, no lost or doubled turn.
3. A score arriving after speech resumed must not shorten or lengthen the new pause.
4. A "mm-hmm" must not consume the response-time measurement or enter history.
5. Smart Turn model missing or failing: conversation works with 300 ms.

---

### Task 1: Scorer
**Files:** Create `backend/app/turn/whisper_features.py` (downloaded from Pipecat, header kept), `backend/app/turn/smart_turn.py`, `backend/scripts/fetch_smart_turn.sh`, `backend/scripts/score_recordings.py`; Test `backend/tests/test_smart_turn.py`.
**Produces:** `SmartTurn(model_path: str).score(pcm: np.ndarray /* int16, 16 kHz */) -> float`; `prepare(pcm) -> np.ndarray` (float32, exactly 128000, last 8 s kept, zeros prepended).
- [ ] Tests: `prepare` pads at the start and keeps the end; features are (80, 800); real model returns 0..1 (skipped if the model is absent).
- [ ] Implement; pin the model's sha256 in the fetch script.
- [ ] Once, compare the features with `transformers.WhisperFeatureExtractor(chunk_length=8)` via `uv run --with transformers`.

### Task 2: Word rules
**Files:** Create `backend/app/turn/words.py`; Test `backend/tests/test_words.py`.
**Produces:** `classify(text, stop, listening) -> "stop"|"listening"|"other"|"none"`; `only_stop(text, stop) -> bool`.
- [ ] Tests: punctuation and case ignored; "hold on" matches as a phrase; "yeah, mhm" is listening; "yeah but no" is other; "" is none; `only_stop("Stop. Wait.")` true, `only_stop("wait what about")` false.

### Task 3: Playback gain and clips, detector end silence, settings
**Files:** Modify `transport/playback.py`, `turn/detector.py`, `config.py`; Tests `test_playback.py`, `test_detector.py`.
**Produces:** `PlaybackTrack.gain: float` (reset by `start_reply`), `play_clip(pcm: bytes)` (no `samples_played`, no `on_first_audio`, dropped by `start_reply`/`flush`); `TurnDetector.set_end_silence(ms: int | None)` (cleared on speech and reset); the settings named in the spec, `smart_turn_model_path`.
- [ ] Tests first for each, then implement.

### Task 4: End-of-turn scoring and false ends
**Files:** Modify `pipeline/session.py`, `main.py`, `tests/fakes.py`; Test `tests/test_turns.py`.
**Consumes:** Tasks 1, 3. **Produces:** `Session(..., scorer=None)`; message `{"type":"turn_decision","turn_id","decision","score","silence_ms"}` with decision `finished|unfinished|silence|listening_sound|cut_in|after_cut_in`.
- [ ] Tests: finished confirms at 7 silent frames; unfinished waits past 10 and confirms by 32; slow or raising scorer falls back to 10; speech resumed discards the score; false end counted from end of speech (1.3 s).

### Task 5: Ducking and stop words
**Files:** Modify `pipeline/session.py`; Test `tests/test_overlap.py`.
**Consumes:** Tasks 2, 3.
- [ ] Tests: speech over a reply ducks; "mhm" restores, records nothing; cough restores after 600 ms; "stop" stops, keeps heard words, no new model call; other words stop and are answered; >1 s stops; reply ending while ducked leaves gain 1.0.

### Task 6: Listening sounds
**Files:** Modify `pipeline/session.py`; create `pipeline/backchannel.py` (`async make_clips(tts, texts=("Mm-hmm.",)) -> list[bytes]`); Test `tests/test_backchannel.py`.
- [ ] Tests: plays at an unfinished pause after 4 s; not before; not again within 6 s; not in history; failed synthesis leaves the session working.

### Task 7: Cutting in
**Files:** Modify `pipeline/session.py`, `pipeline/history.py` (`messages(pending_user, instruction=None)`); Test `tests/test_cut_in.py`.
- [ ] Tests: after 30 s the next short pause is answered with the instruction; carrying on neither ducks nor stops; "stop" does; what was said meanwhile is answered next; setting off disables.

### Task 8: Screen and docs
**Files:** Modify `frontend/src/{transport/events.ts,state/session.ts,audio/responseTimer.ts,App.tsx}`, create `components/TurnPanel.tsx`; update `README.md`; tests beside each.
- [ ] Tests: reducer keeps the latest decision; cut-in turns await no response time; a second reply onset still reports (App drops unwanted ones); panel shows decision, score, silence.
- [ ] Run `uv run pytest -q`, `npx vitest run`, `npm run build`, and a headless-browser smoke run.
