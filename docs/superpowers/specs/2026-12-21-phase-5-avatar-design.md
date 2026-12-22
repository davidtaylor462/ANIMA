# ANIMA Phase 5: the face and Character Forge

Date: 2026-12-21. Status: awaiting approval.

Items marked **(my call)** were chosen by the author, not decided in discussion. Builds on the Phase [1](2026-12-21-phase-1-voice-loop-design.md) to [4](2026-12-21-phase-4-memory-design.md) designs, whose intent, stack and constraints still apply.

## Intent

Anima has a face that talks, reacts and shows her mood, and a user can give her a new one from a single portrait. It has to look good in a live demo and a short recorded walkthrough, on a Mac with no GPU and no extra accounts.

## Goals

- An avatar on the main screen whose mouth follows her voice, that blinks, nods and shows her mood.
- Character Forge: upload a portrait, see it cut out and animated, keep or discard it.
- Replies no slower than without the avatar.

## Non-goals

Video "live moment" clips (designed after this), a 3D model or head turning, exact phoneme lip sync, changing her voice, name or personality with the face, hand or body animation.

## Anti-goals

- A face that looks broken or uncanny: torn edges, a mouth that opens on the chin, frozen eyes.
- Anything that delays or stutters her voice.
- A photo leaving the user's browser.
- The app shipping with a real or existing character's likeness.

## Approaches

| Approach | Gain | Cost |
|---|---|---|
| A. Animate the portrait in the browser | Free, no keys, private, no added delay | Flat picture, small movements, no 3D file |
| B. Rigged 3D head from a photo service | True 3D with lip shapes | Paid account, photo leaves the machine |
| C. Streamed photoreal video | Most lifelike | Paid per minute, sits in the voice path |

**Chosen: A.** The image-to-3D models in the original brief (TRELLIS, TripoSR) give still meshes with no movable mouth or eyelids.

## Design

Everything is in the browser. The server does not change.

### Drawing

The portrait is a texture on a triangle mesh drawn with WebGL, with no 3D or animation library **(my call)**. Moving the mesh points around the eyes, brows, mouth and jaw moves the face; an opening mouth shows a dark interior behind the lips. A character is a picture plus the positions of those features, so the default and uploaded faces use the same code.

### Behaviour

| Input (already in the browser) | What the face does |
|---|---|
| Loudness and tone of her audio | Mouth opens with loudness, rounder or wider with tone |
| Mood | Mouth corners, brows, eyelids, how lively the idle movement is |
| Listening sound, or end of your turn | A nod |
| State | Listening: still and attentive. Thinking: eyes drift aside |
| Nothing | Blinks every few seconds, slight breathing and sway |

The mouth closes when her audio stops, including when interrupted. With the emotion system off, the face is neutral but still talks and blinks. Before connecting, it idles. With the system's "reduce motion" setting on, sway and nods stop **(my call)**.

### Character Forge

A panel to upload a JPEG or PNG. The browser finds the face with the face-landmark model already used for the camera, and removes the background with MediaPipe's segmentation model (licence to be confirmed; fetched by a script like the others). The user sees it animating and chooses to use it. If no face is found, there is more than one, it is too small or turned too far, the eyes are closed or the mouth is wide open, it says which and keeps the current character. Smiles, glasses and hair near the face are accepted, and the user judges the result in the preview **(my call)**. Drawings work only if the face model recognises them **(my call)**; there is no manual point placement.

If background removal cannot be used (licence) or fails on a picture, the portrait is shown with its background in a soft oval frame **(my call)**.

Before the upload is accepted the user ticks that the picture is of themselves or an invented character.

The chosen character is kept in the browser's storage, survives reloads, and can be removed to return to the default. One custom character at a time **(my call)**.

### Default character

An original character drawn for this project in code, with no photo and no likeness of anyone **(my call)**. It needs no face detection, so the app has a face without any download.

### Failure

If WebGL or a model file is unavailable, the conversation works as before and the panel says why.

## Testing

Unit tests for the parts that are plain calculation: mouth shape from audio, mood to expression, blink and nod timing, mesh movement, accepting or rejecting a detected face, storing a character. The look itself is checked by screenshots in a headless browser and by eye. No real person's photo is used to build or check this, and none is committed: the work is checked with drawn faces. How a real photograph looks is for the user to try **(my call)**.

## Done when

1. The mouth visibly follows her speech and closes when she stops or is interrupted.
2. Cheerful and low moods look different.
3. A front-facing photo becomes a talking, blinking avatar without edits, and is still there after a reload.
4. A picture with no face is refused with a reason.
5. Response times with the avatar on match those without.
6. Tests pass and the README covers the face, Character Forge and what is stored.

## Order

As before, built and tested against fake providers. How the mouth looks on the real voice (done-when 1) stays unverified until run with real keys, and a real photograph (done-when 3) until the user uploads one.

## Left to the builder

Mesh layout, movement amounts and smoothing, the default character's art, image size limits, screen layout.
