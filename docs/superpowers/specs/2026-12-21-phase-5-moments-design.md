# ANIMA Phase 5, part 2: live moments

Date: 2026-12-21. Status: awaiting approval.

Items marked **(my call)** were chosen by the author. Builds on the [face design](2026-12-21-phase-5-avatar-design.md) and the earlier phases.

## Intent

During a conversation Anima sometimes "sends" a short clip that fits the moment, or sends one when asked, without her voice ever waiting for it.

## Approaches

| Approach | Gain | Cost |
|---|---|---|
| A. Clips drawn and recorded in the browser | Free, no new key, works with any face | Animation, not AI-generated footage |
| B. AI video service | New footage | Paid, slow, the picture leaves the machine |

**Chosen: A.**

## Design

**Deciding.** The request that already rates each turn's mood also answers: send a clip or not, which scene, a caption of up to 80 characters, and whether the user asked for it **(my call)**. No extra model request, so no extra quota and no delay to the voice. With the emotion system off there are therefore no clips. This stands in for the "tool call" in the original brief. Her prompt says which scenes she can send, so she does not claim she cannot.

A clip the user asked for is always sent. One she thinks of herself is sent at most once every 3 minutes **(my call)**.

**Scenes.** Five, all original drawings in code: rain at a window, sunset, starry night, confetti, snow. Each has its own background, moving particles and expression for her face **(my call)**.

**Making it.** The browser draws the scene, her current face and the caption, and records 6 seconds of silent video in the background **(my call)**.

**Showing it.** A card under the conversation with a player, save and remove. Up to 5, kept until the page is reloaded; nothing is stored or uploaded **(my call)**. While one records, the card says so.

**Failure.** If the browser cannot record, or recording fails, there is no clip and the conversation is unaffected. A setting turns clips off.

## Non-goals

Sound in clips, AI-generated footage, free-form scenes, clips kept across reloads.

## Done when

1. Asking to be shown a sunset produces a playable sunset clip with her face.
2. Her reply is no slower than without clips.
3. Unasked clips are no more frequent than one in 3 minutes.
4. Tests pass and the README covers clips.

Whether the model chooses good moments stays unverified until run with real keys.
