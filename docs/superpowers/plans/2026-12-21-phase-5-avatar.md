# ANIMA Phase 5 (face and Character Forge) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. **Never commit, push or change branches** (user rule; it overrides commit steps).

**Goal:** An avatar that talks, reacts and shows mood, and can be made from one uploaded portrait.

**Architecture:** Browser only; the server does not change. A character is a picture plus a `Rig` of feature boxes. A grid mesh whose rows follow the brows, eyes, mouth and chin is moved by a `Pose`; the pose comes from her audio, mood, turn events and timers.

**Tech Stack:** React, WebGL1, Web Audio, `@mediapipe/tasks-vision` (face landmarker, image segmenter), Vitest.

**Spec:** [docs/superpowers/specs/2026-12-21-phase-5-avatar-design.md](../specs/2026-12-21-phase-5-avatar-design.md)

## Global Constraints

- No new npm dependency. No server change. No photo leaves the browser.
- No real person's photo is used to build or check this, and none is committed.
- The default character is original and drawn in code.
- One custom character, in browser storage.

## Review Focus

1. A large or sideways phone photo: it is turned upright and scaled down, not refused or shown sideways.
2. Several uploads and reconnects in a row: no leaked WebGL or audio contexts, the face never goes blank.
3. A damaged or outdated stored character: the default appears, the page still loads.
4. Uploading during a live conversation: her voice and the response timing carry on.
5. A face close to the picture's edge or oddly proportioned: the mesh never folds over itself.

---

### Task 1: Rig and mesh

**Files:** Create `frontend/src/avatar/{rig,mesh}.ts`, `mesh.test.ts`.

**Produces:**
- `Box { x0, x1, y0, y1 }`; `Rig { width, height, eyes: [Box, Box], brows: [number, number], mouth: { x0, x1, y }, chin: number, face: { x0, x1 } }` (picture pixels, left of the picture first).
- `Pose { open, wide, smile, blink, lid, browRaise, browTilt, gaze, dx, dy, roll }`, `NEUTRAL: Pose`.
- `buildMesh(rig): Mesh { rest: Float32Array, uv: Float32Array, triangles: Uint16Array, gap: Uint16Array }`; `deform(mesh, pose, out?: Float32Array): Float32Array`.

- [ ] Tests (fail first): neutral pose returns `rest`; `open: 1` moves lower-lip vertices down, leaves upper lip within 2 px and the picture's top and bottom rows fixed, and lip corners stay together; `blink: 1` brings each eye's top and bottom rows within 1 px; `smile: 1` raises mouth corners; every combination of extreme pose values, including a rig with the chin near the bottom edge, keeps each column's vertices in non-decreasing y (no folding).
- [ ] Implement; run `npx vitest run src/avatar`.

### Task 2: Mouth from audio, and behaviour

**Files:** Create `frontend/src/avatar/{mouth,animator}.ts` with tests.

**Produces:**
- `mouthShape(samples: Float32Array, spectrum: Uint8Array, sampleRate: number): { open: number, wide: number }` (open 0..1, wide -1..1).
- `class Animator(random?)`: `nod(now)`; `step(now, { mouth, mood: { pleasure, arousal, dominance } | null, status, still: boolean }): Pose`.

- [ ] Tests: silence closes the mouth and louder opens more; low-frequency speech is rounder (`wide < 0`) than high; the mouth is closed within 200 ms of silence; a happy mood gives `smile > 0` and a low one `< 0`, and `null` is neutral; blinks happen every 2–6 s and finish within 300 ms; a nod moves `dy` down and returns within 700 ms; thinking moves `gaze`; `still` keeps `dx`, `dy`, `roll` at 0.
- [ ] Implement; run tests.

### Task 3: Drawing and the main screen

**Files:** Create `frontend/src/avatar/{renderer,defaultCharacter}.ts`, `frontend/src/components/Avatar.tsx` and test; modify `App.tsx`.

**Produces:**
- `Character { picture: TexImageSource, rig: Rig }`; `createRenderer(canvas, character): { draw(pose), dispose() } | null` (null without WebGL); `defaultCharacter(): Character`.
- `<Avatar character stream? mood status decision />`.

- [ ] Test: without WebGL the component shows a note and does not throw; App still renders.
- [ ] Implement: rAF loop; an `AnalyserNode` on `stream`; nod on `listening_sound` and when status becomes `thinking`; reduced-motion sets `still`; dispose context, buffers and audio context on unmount or change.
- [ ] Screenshot the default face at rest, mouth open, blinking, happy and low; look at them and fix what looks wrong.

### Task 4: Character Forge

**Files:** Create `frontend/src/avatar/{portrait,store,forge}.ts` with tests for the first two, `frontend/src/components/CharacterForge.tsx` and test; modify `App.tsx`, `scripts/fetch_face.sh`, `README.md`, `.gitignore` if needed.

**Produces:**
- `rigFromFace(landmarks, blendshapes, width, height): Rig`; `judge(faces, width, height): { ok: true } | { ok: false, reason: string }`; `uprightCrop(landmarks, width, height): { angle, x, y, size }`.
- `saveCharacter(storage, image: string, rig): boolean`; `loadCharacter(storage): { image, rig } | null`; `removeCharacter(storage)`.
- `forge(file: File): Promise<{ image: string, rig: Rig, framed: boolean }>` (rejects with a readable reason).

- [ ] Tests: judge refuses no face, two faces, too small (under 128 px or 20% of the width), turned, eyes closed (`eyeBlink` > 0.5 either), mouth open (`jawOpen` > 0.35) each with its own reason, and accepts a plain face; rig boxes come from the named landmarks in order; a tilted face gets the levelling angle; load returns null for missing, broken JSON, wrong shape and non-finite numbers; a full storage returns false; the panel's upload stays disabled until the consent box is ticked.
- [ ] Implement: JPEG/PNG up to 15 MB, `createImageBitmap(file, { imageOrientation: 'from-image' })`, scale to 1600 px, landmarker in IMAGE mode with `numFaces: 2`, rotate and crop to 768 px, detect again on the crop, selfie segmenter for alpha, soft oval if it cannot load or keeps under 5% or over 98%.
- [ ] Check the segmenter model's licence from its model card before adding it to `fetch_face.sh` with a pinned SHA-256.
- [ ] `npx vitest run`, `npm run build`, headless smoke: talk with the fake providers, upload a drawn face, reload, remove.
