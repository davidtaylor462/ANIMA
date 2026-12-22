# Phase 3 Emotion Control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A mood with inertia, moved by words, voice and face, shaping what Anima says, how she sounds and when she cuts in.

**Architecture:** `app/emotion/` holds pure units (dynamics, voice meter, output mappings) and one Groq adapter (rater). `Session` ticks the mood on the audio clock. The browser reduces the camera to two numbers.

**Tech Stack:** as before, plus `@mediapipe/tasks-vision` (Apache-2.0), self-hosted wasm and model.

**Spec:** docs/superpowers/specs/2026-12-21-phase-3-emotion-design.md

## Global Constraints

- No commits, pushes or branch changes.
- Nothing added to the reply path's waiting; the rating is a background task.
- Baseline P 0.2, A 0, D 0; affinity 0.3; tick 500 ms; attack 0.5; release half-life 30 s; emotions neutral, calm, content, sad, excited; speed 0.9-1.15; cut-in 15-45 s.
- `emotion_enabled=false` must give exactly Phase 2 behaviour.

## Review Focus

1. A failed, slow, rate-limited or malformed rating: conversation and replies unaffected.
2. A warm sentence right after a hurtful one must not snap the mood back.
3. Junk face messages (wrong types, NaN, huge values) are ignored or clamped.
4. Camera denied, model files missing or no face: conversation continues, panel says why.
5. Camera released when switched off or disconnected.

---

### Task 1: Mood dynamics and outputs
**Files:** Create `backend/app/emotion/{__init__,state,outputs}.py`; Test `backend/tests/test_mood.py`.
**Produces:** `Mood()` with `values: (p,a,d)`, `affinity`, `moved_by: str`, `rate(Rating)`, `face(valence, arousal, now)`, `voice(arousal, now)`, `tick(now)`; `Rating(pleasure, arousal, dominance, warmth)` as offsets from baseline; `describe(mood)->str`; `style(mood)->{"emotion","speed"}`; `cut_in_after(mood, base)->float`.
- [ ] Tests: reaches a rating within 2 s; half-way back after about 30 s; a warm rating after a hurtful one moves pleasure under 0.15; face/voice only nudge and expire after 1.5 s; mappings and clamps.

### Task 2: Voice meter
**Files:** Create `backend/app/emotion/voice.py`; Test `backend/tests/test_voice.py`.
**Produces:** `VoiceMeter().feed(frame: np.ndarray)` (speech frames only), `arousal() -> float|None` (None until 90 frames).
- [ ] Tests: louder or higher than your average is positive, quieter negative, steady near 0, pitch found for a sine.

### Task 3: Rater and voice style
**Files:** Create `backend/app/emotion/rater.py`; modify `providers/tts.py`, `types.py`, `pipeline/reply.py`, `config.py`; Test `tests/test_rater.py`, `test_tts.py`.
**Produces:** `GroqRater(api_key, model, client=None).rate(user_text, last_reply) -> Rating | None`; `Tts.open(style: dict|None = None)` sending `generation_config`.
- [ ] Tests: parses and clamps JSON; bad output gives None; 429 raises ProviderError with retry_after; style appears in every message of the reply only when given.

### Task 4: Session wiring
**Files:** Modify `pipeline/session.py`, `main.py`, `tests/fakes.py`; Test `tests/test_emotion_session.py`.
**Consumes:** Tasks 1-3. **Produces:** `Session(..., rater=None)`; message `{"type":"mood","pleasure","arousal","dominance","affinity","moved_by"}`; client message `{"type":"face","valence","arousal"}`; log fields `emotion`, `mood`.
- [ ] Tests: rating applies to the next reply and never delays this one; failure and 429 harmless; take-back rates once; face moves mood, junk does not; prompt and style follow the mood; cut-in threshold follows arousal; disabled means none of it.

### Task 5: Browser
**Files:** `frontend/src/{transport/events.ts,state/session.ts,App.tsx}`, `vision/{faceSignals.ts,useFaceSignals.ts}`, `components/{MoodPanel,CameraToggle}.tsx`, `frontend/scripts/fetch_face.sh`, `.gitignore`, `README.md`, tests beside each.
**Produces:** `faceSignals(categories) -> {valence, arousal}`; `useFaceSignals(enabled, video, send) -> error string|null`.
- [ ] Tests: smile positive, frown negative, wide eyes and open jaw raise arousal; reducer keeps the mood; panel renders bars and affinity.
- [ ] Run both suites, build, and a headless smoke run with a fake camera.
