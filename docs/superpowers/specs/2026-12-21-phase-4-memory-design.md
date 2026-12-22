# ANIMA Phase 4: memory and inspector

Date: 2026-12-21. Status: approved.

Items marked **(my call)** were chosen by the author, not decided in discussion. Builds on the Phase [1](2026-12-21-phase-1-voice-loop-design.md), [2](2026-12-21-phase-2-turn-taking-design.md) and [3](2026-12-21-phase-3-emotion-design.md) designs, whose intent, stack and constraints still apply.

## Intent

Anima remembers the user between conversations without making any reply wait, and a viewer can watch memories form and be used.

## Goals

- Remember facts ("your dog is Milo") and events with their feeling and any follow-up ("anxious about a job interview, ask how it went").
- Find them while the user is still speaking.
- Save new ones after Anima has started replying.
- Show them, show which were used, and let the user delete them.

## Non-goals

Accounts or more than one user, a graph database, encryption at rest, editing memory text by hand, Anima speaking first.

## Anti-goals

- A reply that waits for memory.
- Anima reciting her notes, or bringing up something the user deleted.
- A public demo where one visitor hears another's memories.

## Approaches

| Approach to finding memories | Gain | Cost |
|---|---|---|
| A. Local meaning search | Matches different wording, no API calls | A model download and processor time |
| B. Keyword search | Simplest, instant | Misses other wording |
| C. Hosted embeddings and vector database | Production-like | Another key and a network delay |

**Chosen: A**, stored in SQLite and compared in Python. No `sqlite-vec` or Qdrant: a few hundred memories do not need them **(my call)**.

## Design

### What is stored

One SQLite file on the machine, ignored by git. Each memory has a kind (fact or event), a sentence, an optional feeling and follow-up with the date it becomes due, dates, and its meaning vector from a small local ONNX sentence model running on the processor.

### Finding

As the partial transcript grows, the newest text is searched in the background, never more often than every 300 ms **(my call)**. When the reply is generated it takes whatever result is ready and does not wait. Up to 3 memories above a similarity threshold are added to the prompt, with how long ago each was learned **(my call)**. A search that is late, or fails, means a reply without memories.

### Saving

Every 4 user turns, once Anima starts replying, and when a session ends, one Groq request reads the recent exchange and related existing memories and returns memories to add or update **(my call)**. A near-duplicate updates the old memory instead of adding one. A new contradicting fact replaces the old one. Saving at session end must not delay closing or a new connection.

The request has its own model setting, defaulting to the rating model. It is skipped while rate limited. Unread turns are held in the server's memory and retried while it runs; raw transcript is never written to disk, so turns still unread when the server stops are lost **(my call)**. Passwords, card numbers and identity numbers are never stored **(my call)**.

### Across sessions

Memories and affinity persist. Mood starts at baseline each session **(my call)**. A follow-up that is due is added to the prompt of a new session's first reply, so Anima can ask; she then counts it as asked **(my call)**. The saving request is told today's date so it can set the due date ("interview on Friday" is asked about from Friday). With no date in what was said, it is due from the next day **(my call)**.

### Deleting

Deleting a memory removes it, discards turns not yet saved, and clears the current conversation's history, so it can be neither repeated nor saved again from earlier talk. If the user says it again, it is remembered again. **Delete all** also resets affinity: Anima starts over as a stranger **(my call)**.

### Screen

A memory inspector: facts and events, new or changed ones highlighted, those used in the latest reply marked, delete one and delete all (with a confirmation). The latency panel shows that memory added no wait.

### Privacy and hosting

Memory text is sent to Groq as part of prompts and saving requests, and is stored unencrypted on this machine. A setting turns memory off, leaving Phase 3 behaviour. With one user and no accounts, a public demo must run with memory off **(my call)**.

## Testing

Unit tests for storage, search, saving and deleting with fake providers and a fake embedder; one test with the real embedding model showing that a differently worded question finds the right memory.

## Done when

1. A fact told in one session is used when asked about in the next, in different words.
2. Replies are no slower with memory on than off.
3. The inspector shows a memory within 4 turns of it being said, or on ending the session.
4. A deleted memory never comes up again.
5. Tests pass and the README covers memory, deletion and the hosting limit.

## Order

As in Phase 3, built and tested against fakes; done-when 1 to 3 stay unverified until run with real keys.

## Left to the builder

The embedding model (licence, size and speed to be confirmed), the similarity threshold, table layout, prompt wording, message formats and panel styling.
