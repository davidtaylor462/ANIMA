# ANIMA Phase 3: emotion control and webcam

Date: 2026-12-21. Status: approved.

Items marked **(my call)** were chosen by the author, not decided in discussion. Builds on [Phase 1](2026-12-21-phase-1-voice-loop-design.md) and [Phase 2](2026-12-21-phase-2-turn-taking-design.md), whose intent, stack and constraints still apply.

## Intent

The product brief asks for more than telling the model to "be happy": Anima keeps a mood with inertia and decay, moved by several inputs and shaping several outputs, and a viewer can watch it happen.

## Goals

- A mood (pleasure, arousal, dominance) and an affinity that persist across turns.
- Words, voice and face all move it.
- It changes what Anima says, how she sounds and how readily she cuts in.
- The screen shows the mood and what last moved it.
- No added wait before a reply.

## Non-goals

Avatar (Phase 5), memory or any mood kept after the session ends (Phase 4), recognising named emotions from the face, training a model, languages other than English.

## Anti-goals

- A mood that swings on every sentence, or one that never visibly moves.
- A companion that turns hostile or guilt-trips the user.
- Video or audio leaving the machine for emotion purposes beyond what speech recognition already receives.

## Approaches

| Approach to judging words | Gain | Cost |
|---|---|---|
| A. Local word list | Free, instant | Misses context and sarcasm |
| B. Separate model call per turn | Understands meaning, adds no wait | More requests; may apply one reply late |
| C. Rating inside the reply call | One call, applies at once | Delays first words, fragile |

**Chosen: B.**

## Design

### The mood

It is **Anima's** mood, moved by what the user says and shows, not a copy of the user's **(my call)**. Three values from -1 to 1: pleasure, arousal, dominance. Baseline: 0.2, 0.0, 0.0 **(my call)**. Affinity is 0 to 1, starts at 0.3 and moves slowly **(my call)**.

Every 500 ms each value steps towards a target: quickly (rate 0.5) when the target is further from baseline, slowly when returning, with a half-life of 30 s back to baseline **(my call)**. This replaces the brief's single-rate formula, which can neither reach its target nor hit fast and fade slowly.

### Inputs

| Input | Where | What it moves |
|---|---|---|
| Words | A second Groq request per confirmed turn, returning how this message should move Anima's mood and affinity | All three, and affinity |
| Voice | Server, loudness and pitch compared with the speaker's own running average | Arousal, lightly |
| Face | Browser, MediaPipe Face Landmarker, reduced to smile/frown and alertness numbers, twice a second | Pleasure and arousal, lightly **(my call)** |

Words weigh most; voice and face only nudge **(my call)**. A missing input is ignored.

The rating request runs beside the reply and never delays it. When it arrives, the new mood applies from the next reply onwards. It is skipped while the model is rate limited: replies come first. A failed or unreadable rating changes nothing. The model that reads the user's words for the reply still reacts to them directly.

### Outputs

| Output | How |
|---|---|
| What she says | A short plain-language description of mood and affinity added to the prompt |
| How she sounds | Cartesia emotion and speed, chosen once per reply: neutral, calm, content, sad, excited; speed 0.9 to 1.15 **(my call)**. Never angry or scared **(my call)** |
| Cutting in | The 30 s threshold moves between 15 s (high arousal) and 45 s (low) **(my call)** |

Cartesia labels emotion control beta. If it is inaudible with the current voice, we choose an emotive voice. `excited` must be confirmed to work.

### Screen and camera

A mood panel: three bars and affinity, with the last input that moved them. The camera is off until the user turns it on, with a small preview while on. Only the derived numbers are sent to the server.

A setting turns the whole emotion system off, so response time and behaviour can be compared. The turn log records the mood numbers, not words or video.

## Testing

- Unit tests for the mood dynamics, each input's mapping and each output's mapping, with fake providers.
- A short scripted conversation in the README for live checking: praise, insult, excitement, silence.

## Done when

1. After a hurtful remark, pleasure visibly drops by the next reply and is still below halfway recovered 20 s later.
2. Smiling or frowning at the camera moves the panel.
3. The difference between a cheerful and a low mood is audible in a reply.
4. Median response time with emotion on is no worse than with it off.
5. Tests pass and the README covers the new behaviour and the camera.

## Rate limits

Free tiers are still assumed. The rating model is its own setting, by default a different one from the reply model so the two do not share a quota **(my call)**. Which model, and its current limits, are to be checked against Groq's documentation before building.

## Order

Nothing has yet run against the real services, so Phase 3 is built and tested against fakes, with voice and emotion values as settings, and ends with a live checklist **(my call)**. Done-when 1 to 4 stay unverified until someone runs that checklist with real keys. The Phase 1 live check comes first for any tuning.

## Left to the builder

Prompt wording, the blendshape and pitch formulas, message formats, class design and panel styling. MediaPipe's model licence and size are to be confirmed from official sources.
