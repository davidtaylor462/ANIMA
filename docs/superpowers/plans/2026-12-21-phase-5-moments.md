# ANIMA Phase 5, part 2 (live moments) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. **Never commit, push or change branches** (user rule).

**Goal:** Anima sends short clips that fit the moment, or when asked, without delaying her voice.

**Spec:** [design](../specs/2026-12-21-phase-5-moments-design.md)

## Global Constraints

No new dependency, no extra model request, nothing uploaded. Scenes: `rain`, `sunset`, `stars`, `confetti`, `snow`. Caption at most 80 characters. Unasked at most once per 180 s. 6 s silent video. At most 5 kept.

## Review Focus

1. A rating that is slow, wrong-shaped or fails: the mood and the conversation are unaffected, no clip.
2. Several clips asked for in a row: recorded one at a time, no leaked WebGL contexts or object URLs.
3. A browser without WebM recording: an MP4 is made, or the card says it cannot, never a stuck "recording".
4. The tab is hidden while recording: it still finishes.
5. Taking back or deleting mid-turn: no clip from words that were withdrawn.

### Task 1: The server decides

Files: `app/emotion/{rater,state}.py`, `app/pipeline/session.py`, `app/config.py`; tests `test_rater.py`, `test_moments.py`.

- `Moment(scene, caption, asked)`; `Rating.moment: Moment | None = None`; settings `moments_enabled = True`, `moment_interval_s = 180.0`; message `{"type": "moment", "turn_id", "scene", "caption"}`; a prompt note naming the scenes.
- Tests: parse reads a moment and drops an unknown scene, empty caption or wrong shape while keeping the mood; long captions are cut to 80; asked is always sent; unasked waits for the interval; off means no message and no note.

### Task 2: The browser makes it

Files: `frontend/src/moments/{scenes,record}.ts`, `components/Moments.tsx`, `state/session.ts`, `transport/events.ts`, `App.tsx`, `README.md`.

- Reducer keeps the newest 5 with their own ids, across reconnects.
- `record(character, moment): Promise<Blob>`; one recording at a time.
- Tests: reducer; every scene draws; caption wraps within 3 lines; mime choice; the card without MediaRecorder says so. Then a headless run that asks for a sunset and plays the result.
