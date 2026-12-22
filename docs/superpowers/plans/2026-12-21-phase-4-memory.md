# Phase 4 Memory and Inspector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Facts and events remembered across sessions, found while the user speaks, saved after the reply starts, visible and deletable.

**Architecture:** `app/memory/` holds storage, embedding, a Groq extractor and one app-wide `MemoryService`. `Session` prefetches on partial transcripts, adds results to the prompt and reports turns to save.

**Tech Stack:** as before, plus SQLite, all-MiniLM-L6-v2 int8 ONNX (Apache-2.0) and `tokenizers<1`.

**Spec:** docs/superpowers/specs/2026-12-21-phase-4-memory-design.md

## Global Constraints

- No commits, pushes or branch changes. No raw transcript written to disk.
- Top 3, threshold 0.3, search at most every 300 ms, save every 4 user turns and at session end, duplicate above 0.9.
- `memory_enabled=false` must give exactly Phase 3 behaviour.

## Review Focus

1. A short question with no partial transcript must still recall.
2. A delete while a save is in flight must not bring the memory back.
3. A slow, failing or rate-limited save or search never delays or breaks a reply.
4. A reload mid-conversation saves what was said and does not block the new connection.
5. Passwords and card numbers never reach the database.

---

### Task 1: Store and embedder
**Files:** Create `backend/app/memory/{__init__,store,embed}.py`, `backend/scripts/fetch_embedder.sh`; Test `tests/test_memory_store.py`.
**Produces:** `Memory(id, kind, text, feeling, follow_up, due, asked, created, updated)`; `MemoryStore(path)` with `add(kind,text,feeling,follow_up,due,vector)->int`, `update(id, ...)`, `delete(id)`, `delete_all()`, `all()`, `search(vector,k,threshold)->list[Memory]`, `nearest(vector)->(Memory, float)|None`, `due(today)`, `mark_asked(ids)`, `affinity(default)`, `set_affinity(x)`; `Embedder(dir).embed(text)->np.ndarray` (unit length).
- [ ] Tests: add/search/threshold/update/delete survive reopening; real model finds "puppy" for a dog memory.

### Task 2: Extractor and service
**Files:** Create `memory/{extract,service}.py`; Test `tests/test_memory_service.py`.
**Produces:** `GroqExtractor(api_key, model, client=None).extract(turns, existing, today)->list[Change]`; `MemoryService(store, embedder, extractor, settings)` with `search`, `add_turn(said_before, user_text)->bool` (True when due to save), `save()`, `save_soon()`, `delete(id)`, `delete_all()`, `listeners`, `close()`.
- [ ] Tests: parse and drop sensitive; add, update, duplicate; failed save keeps turns; delete during save discards it.

### Task 3: Session and server
**Files:** Modify `pipeline/{session,history}.py`, `main.py`, `config.py`, `tests/fakes.py`, `.gitignore`; Test `tests/test_memory_session.py`.
**Consumes:** Task 2. **Produces:** `Session(..., memory=None)`; messages `memories`, `memory_used{turn_id,ids,waited_ms}`; client messages `memory_delete{id}`, `memory_delete_all`; log fields `memory_ms`, `memories_used`.
- [ ] Tests: recall from partials and from the final text; follow-up asked once; saved every 4 turns and at close; delete clears history; affinity persists; disabled means none of it.

### Task 4: Inspector
**Files:** `frontend/src/{transport/events.ts,state/session.ts,App.tsx,components/{MemoryInspector,LatencyPanel}.tsx}`, `README.md`.
- [ ] Tests: reducer marks new and changed, keeps used ids; inspector lists, highlights and deletes; delete all asks first.
- [ ] Both suites, build, headless smoke run across a reconnect with the real embedder.
