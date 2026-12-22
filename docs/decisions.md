# Decisions and open items

Judgement calls made while building Phases 1 to 3, with what each costs if wrong, and the review points left for later.

## Phase 1: calls made

- stay on main, no commits or branches (user instruction overrides skill) — final review reads the working tree — cost if wrong: none
- plan text is verbatim in context, so per-task briefs are not re-read — cost if wrong: a detail drifts; final review checks against the plan
- create the TurnTimer at DRAFT_SILENCE and pass it to the draft — cost if wrong: breakdown misses early stages
- write the record when the reply has ended and client_timing is in, else at next turn or close — cost if wrong: log written slightly later
- Cartesia's expired-context error shape is undocumented, so a new context is started proactively after 0.8 s without audio instead of on error — cost if wrong: a seam in speech, or words lost if expiry differs
- audio dropped during a Deepgram outage still advances the adapter's clock, else later words would be filtered as old — cost if wrong: none seen
- a turn's log record is written 1.2 s of audio after the turn (not on client_timing), so a late false end is recorded; a rate limit longer than 10 s drops the turn with a message instead of waiting — cost if wrong: log lags; a turn is dropped that could have waited
- an empty transcript message removes a taken-back turn's lines from the screen — cost if wrong: a duplicated line
- Deepgram 4xx (except 429) ends recognition for the session — retrying a bad key cannot help — cost if wrong: a reload is needed after a transient 4xx
- a cough may still show "thinking" for up to 1 s when Deepgram sends no reply — ending earlier risks cutting real words — cost if wrong: a visible pause
- no-auth /offer, free-tier limits, speaker self-interrupt, Groq stream params left to the live run — declined by reviewer, stand — cost if wrong: found at Task 9

## Phase 1: left for later

- a very short "yes" spoken over the reply's tail opens no turn
- empty model output is silent and counted as a reply
- a failed draft is reused instead of retried
- Cartesia rollover on the final empty send may open an empty context
- Cartesia socket loss waits out the timeout
- Cartesia error text uses title only
- shutdown hardening; silent death of run()/sender tasks
- stale grey lines after wordless or failed turns
- odd-length audio chunk would misalign playback
- one loud frame cancels a draft
- keys not SecretStr, "Nothing was heard." wording, no max tokens, cold first turn, background-tab timer

## Phase 2: calls made

- stay on main, no commits (user instruction) — cost if wrong: none
- "approved, please implement plan" read as design approval + write the plan and execute it Native without a second plan approval — cost if wrong: rework of plan choices
- an utterance that is only stop words and interrupted her is not answered — "stop" asks for quiet — cost if wrong: a wanted reply to "wait" is missing
- stop words are matched anywhere in what is said over her, also during a cut-in — design table says "heard", — cost if wrong: "we can't stop now" silences her
- the detector is held on an overlapping sound for at least 1000 ms so it can be judged — cost if wrong: none seen
- a cough may still take up to 600 ms before volume returns — spec value
- resuming after a cut-in turn is not counted as a false end — carrying on is expected there — cost if wrong: count slightly low
- cut-in, answers to what was said during it, and stops have no browser response time — nothing honest to measure — cost if wrong: fewer samples
- a cough's volume returns up to ~0.8 s after it ends when the recogniser sends nothing (spec says 600 ms) — judging earlier drops real words — cost if wrong: a slightly long dip
- "yes" is not added to the listening words — it often answers a question — cost if wrong: "yes" over her stops her
- with slow interim results a real interruption hears her at 20% for up to 1 s before she stops — spec design — cost if wrong: feels sluggish

## Phase 2: left for later

- stop-only utterance is answered when ducking is off
- stop turns briefly show "thinking" before "stop"
- a noise blip right as a cut-in is stopped can leave a turn open
- a cough while she is thinking can still count as a false end
- hard-coded threshold/model path in score_recordings.py; hold and false-end windows are constants, not settings
- a connection accepted then closed by Deepgram gets no backoff

## Phase 3: calls made

- rating model defaults to openai/gpt-oss-120b with JSON output — Groq docs refused fetches, unverified — cost if wrong: ratings fail quietly, mood moves only by voice and face
- rating is requested once the transcript is final, not at draft time — drafts are often discarded and limits are tight — cost if wrong: mood arrives later
- words rating pulls for 3 s, then the mood drifts home — gives inertia — cost if wrong: tuning
- voice is measured only from the user's own turns, not sounds over her reply — echo — cost if wrong: misses raised voice when interrupting
- ratings pause at least 60 s after a 429 — cost if wrong: stale mood
- crossing baseline is always the slow way: a mood recovers home before it can swing the other way — cost if wrong: an apology feels slow to land
- face cannot speed recovery past baseline — same rule — cost if wrong: smiling feels weak after an insult
- mood thresholds sit evenly around the baseline (±0.2, ±0.5) — cost if wrong: tuning
- word ratings stop for the session on 401/403/404, or three rejected requests in a row, and the panel says so — cost if wrong: a reload is needed

## Phase 3: left for later

- a face message with an absurdly large integer raises in the channel handler instead of being ignored
- a taken-back sentence whose first half was already rated counts twice towards affinity
- voice reading is weak: browser automatic gain control flattens loudness, faster speech reads as noise, a quiet mic loses pitch
- an error inside the face-tracking timer repeats with no note
- `excited` is outside Cartesia's primary emotions and needs a live check

## Phase 4: memory

### Rulings

- A reply waits up to 50 ms for a memory search when none matches the final words, because short questions have no partial transcript to search ahead of. The spec said it does not wait. Measured about 3 ms.
- Per-conversation memory logic lives in `app/memory/recall.py`, not in the session.
- A follow-up counts as asked only once she has said something containing a question mark. The spec said adding it to the first reply was enough, but then she could answer "Hi there." and never ask. If her question is about something else, the follow-up is still counted.
- Deleting while a reply is being prepared makes her answer again without it. Deleting while she is saying something that used the deleted memory stops her. The spec did not cover this.
- The sensitive-data filter errs towards dropping: it also drops phone numbers and other numbers of seven or more digits.

### Left for later

- The sensitive-data filter is a pattern list, so a secret phrased in an unforeseen way can get through if the extraction model also ignores its instruction.
- What is being said at the moment of a delete stays in the current conversation's history, without the reply.
- A turn is not remembered if the reply fails before it is built (long rate limit), if the page closes before the reply starts, or if "stop" ends a cut-in before any audio.
- An extractor answer in the wrong shape discards those turns. A permanent non-fatal error, such as a model that rejects `reasoning_effort`, is retried every turn and not shown in the inspector.
- After a long outage, the 50-turn cap can drop a turn that was never read.
- A turn opened by "stop" during a cut-in, with no speech detected, keeps an old delete counter and is not saved.
- Memory search misses loosely related wording ("satay sauce" does not reach a peanut allergy).

## Phase 5: face and Character Forge

### Rulings

- A background mask is used only if it keeps the eyes, mouth, cheeks and chin whole; otherwise the portrait is shown in the oval frame. The first version checked only the total area kept.
- The default face's smile was enlarged after looking at it.

### Left for later

- A lost WebGL context leaves the face blank until reload.
- Building a face blocks the page for about 150 ms twice, so a reply arriving then can show a response time that much too high.
- Blinking while the eyes drift aside can flip a few thin triangles along the lid for a fraction of a second.
- A stored character is checked for shape, not sense; a hand-edited one can draw oddly until the default is restored.
- A face narrower than 20% of the picture is refused even if it has enough pixels, and so are files over 15 MB.
- If saving a new face fails, a reload brings back the previous one.
- One segmentation result is not released when the oval fallback is used.

## Phase 5, part 2: live moments

### Rulings

- A clip is sent once her reply is audible (or the reply ends), so words taken back send nothing.
- Her prompt says she will try to send a clip, not that she is sending one: the model that decides is separate and can decline or fail.
- Clip cards sit above the conversation, not under it as the design said, so a new clip is seen without scrolling.
- Recording uses a timer so that a hidden tab can finish; not verified in a hidden tab.

### Left for later

- "Delete all" leaves clips already sent on screen; deleting one memory does not stop a clip for the turn in progress.
- The 3-minute limit restarts when you reconnect.
- Several clips asked for in a row record one after another, 6 seconds each.
