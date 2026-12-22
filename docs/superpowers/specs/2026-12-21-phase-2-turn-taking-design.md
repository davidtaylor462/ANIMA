# ANIMA Phase 2: smarter turn-taking

Date: 2026-12-21. Status: approved.

Items marked **(my call)** were chosen by the author, not decided in discussion. Builds on [Phase 1](2026-12-21-phase-1-voice-loop-design.md), whose intent, stack and constraints still apply.

## Intent

Phase 1 decides turns from silence alone: it waits the same time however you sound, and any sound over 180 ms stops Anima. Phase 2 makes the conversation behave more like one between people, and makes that visible to someone watching the demo.

## Goals

- Answer sooner after a finished sentence, and wait longer when you are mid-thought.
- Your "mhm" and "yeah", and coughs, no longer stop Anima.
- Anima says "mm-hmm" while you talk at length, without taking the turn.
- Anima can cut in on purpose.
- The screen shows each turn decision and why.

## Non-goals

Emotion or mood (Phase 3, including any link to how readily Anima interrupts), memory, avatar, other languages, training or fine-tuning a model.

## Anti-goals

- Faster replies bought by cutting people off more often.
- A feature that only looks right in a scripted demo.

## Approaches

| Approach | Gain | Cost |
|---|---|---|
| Smart Turn plus simple rules | Local, fast, no extra API calls | Judges how you sound more than what you mean |
| Language model judges each pause | Understands meaning | Adds delay and uses rate limits |
| Smart Turn, model for unclear cases | Probably most accurate | Most to build and tune |

**Chosen: Smart Turn plus simple rules.**

## Design

### End of turn

At the first short silence (the existing 150 ms draft point), Smart Turn scores the current utterance's last 8 seconds, off the event loop.

- **Sounds finished:** confirm the turn at 200 ms of silence **(my call)**.
- **Sounds unfinished:** keep waiting, up to 1000 ms **(my call)**, then answer anyway.
- **Model unavailable or slower than 100 ms:** fall back to Phase 1's 300 ms.

Speaking again cancels the decision, and the next pause is scored afresh. A setting turns Smart Turn off, so both behaviours can be compared. All thresholds are settings.

### Your sounds while Anima speaks

At 180 ms of speech Anima drops to a low volume instead of stopping **(my call)**, then:

| What is heard | Result |
|---|---|
| "stop", "wait", "hold on" | Stop at once |
| Only listening words ("mhm", "yeah", "okay", "right", "uh-huh") | Full volume again; nothing is recorded |
| No words within 600 ms and the sound has ended | Full volume again |
| Any other words, or speech lasting over 1 s | Stop, as in Phase 1 |

The word lists are settings. A stop keeps only the words heard, as in Phase 1. This removes Phase 1's limit where a cough stops the reply for good.

### Anima's listening sounds

After you have been talking for 4 s, a pause that sounds unfinished may get a quiet "mm-hmm", at most once every 6 s **(my call)**. The clips are made with the same voice when the session starts, so playing one costs no wait. They are not added to history, do not count as a reply, and are not measured as response time.

### Cutting in

One rule **(my call)**: after you have talked for 30 s, Anima takes the floor at your next short pause, with an instruction to interject kindly and briefly. At most once per turn. A setting turns it off.

"Talking for 4 s" and "for 30 s" both count within one turn; a reply from Anima ends the count **(my call)**. So cutting in happens only in a real monologue, one without finished-sounding pauses, and will be rare in ordinary talk.

While cutting in, Anima holds the floor **(my call)**: she says one short sentence, your carrying on neither cancels nor stops it (only "stop", "wait" or "hold on" do), and what you say meanwhile is kept and answered in the next turn.

### Screen

A turn panel showing the latest decision (finished, unfinished, listening sound, cut in), the Smart Turn score and the silence waited.

### Counting false turn ends

A false turn end is you resuming within 1.3 s of the **end of your speech** after the turn was confirmed **(my call)**. Phase 1 counts from the moment of confirmation, which would favour whichever setting confirms sooner. The new rule applies with Smart Turn on and off.

## Testing

- Unit tests for each rule, with a fake scorer and fake providers.
- A small set of recordings in your own voice, labelled finished or unfinished (about 20 of each), with a script that reports how often Smart Turn is right.

## Done when

1. Compared on real use with Smart Turn on and off: median response time and false turn ends are both reported, and false turn ends are no worse.
2. "Mhm" and a cough leave Anima talking; "stop" silences her.
3. A listening sound does not make Anima hear herself, on speakers.
4. Tests pass and the README covers the new behaviour.

## Order

Phase 1's live check comes before tuning anything here: without it there is no baseline to compare against.

## Left to the builder

How the model's audio features are computed, class design, message formats and panel styling. The model version and licence are to be confirmed from the official repository.
