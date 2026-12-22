import asyncio
import json
from datetime import date

from app.emotion.state import Rating
from app.memory.service import MemoryService
from app.memory.store import MemoryStore
from tests.fake_memory import FakeEmbedder, FakeExtractor
from tests.fakes import FakeRater, settle


def memory(tmp_path, *facts, **follow):
    store = MemoryStore(str(tmp_path / "m.db"))
    embedder = FakeEmbedder()
    for text in facts:
        store.add("fact", text, None, None, None, embedder.embed(text))
    for text, question in follow.items():
        store.add("event", text, None, question, date.today().isoformat(), embedder.embed(text))
    return MemoryService(store, embedder, FakeExtractor(), threshold=0.3, top_k=3, save_every=4)


def prompt(d, call=-1):
    return " ".join(m["content"] for m in d.llm.calls[call] if m["role"] == "system")


async def test_a_short_question_recalls_without_any_partial(drive, tmp_path):
    d = drive(memory=memory(tmp_path, "my dog is milo"))
    await settle()
    await d.say("who is my dog")
    assert "my dog is milo" in prompt(d)
    used = d.of("memory_used")[-1]
    assert used["ids"] == [1] and used["waited_ms"] < 50


async def test_partial_words_are_searched_while_the_user_speaks(drive, tmp_path):
    service = memory(tmp_path, "my dog is milo")
    d = drive(memory=service)
    await settle()
    await d.speak(10)
    d.hear("who is my dog")
    await d.speak(2)
    await settle()
    assert service.embedder.calls[-1] == "who is my dog" and not d.llm.calls


async def test_unrelated_talk_and_a_slow_search_add_nothing(drive, tmp_path):
    service = memory(tmp_path, "my dog is milo")
    d = drive(memory=service)
    await settle()
    await d.say("capital of france")
    assert "milo" not in prompt(d)
    service.embedder.delay = 0.3
    await d.say("who is my dog")
    assert "milo" not in prompt(d) and d.playback.audio


async def test_a_due_follow_up_is_asked_once_in_the_first_reply(drive, tmp_path):
    service = memory(tmp_path, **{"job interview": "How did the interview go?"})
    d = drive(memory=service)
    await settle()
    d.llm.tokens = ["How did the interview go?"]
    await d.say("hello")
    assert "How did the interview go?" in prompt(d)
    await d.say("and then")
    assert "How did the interview go?" not in prompt(d)
    assert service.store.due(date.today()) == []


async def test_saved_every_four_turns_and_at_the_end(drive, tmp_path):
    service = memory(tmp_path)
    d = drive(memory=service)
    await settle()
    for i in range(4):
        await d.say(f"turn {i}")
    assert len(service.extractor.calls) == 1
    turns = service.extractor.calls[0][0]
    assert turns[0] == ("", "turn 0") and turns[1] == ("Sure.", "turn 1")
    await d.say("last one")
    await d.session.close()
    await settle()
    assert service.extractor.calls[-1][0] == [("Sure.", "last one")]


async def test_closing_does_not_wait_for_the_save(drive, tmp_path):
    service = memory(tmp_path)
    service.extractor.gate = asyncio.Event()
    d = drive(memory=service)
    await settle()
    await d.say("hello")
    await asyncio.wait_for(d.session.close(), 1)
    service.extractor.gate.set()


async def test_delete_clears_the_talk_and_updates_the_screen(drive, tmp_path):
    service = memory(tmp_path, "my dog is milo")
    d = drive(memory=service)
    await settle()
    assert [m["text"] for m in d.of("memories")[-1]["items"]] == ["my dog is milo"]
    await d.say("who is my dog")
    await d.session.client_message({"type": "memory_delete", "id": True})
    await d.session.client_message({"type": "memory_delete", "id": 1})
    await settle()
    assert d.of("memories")[-1]["items"] == [] and d.roles() == []
    await service.save()
    assert not service.extractor.calls  # the unsaved turn went too
    await d.say("who is my dog")
    assert "milo" not in prompt(d)


async def test_affinity_carries_over_and_delete_all_resets_it(drive, tmp_path):
    service = memory(tmp_path, "x")
    d = drive(memory=service, rater=FakeRater(Rating(0, 0, 0, 1.0)))
    await settle()
    await d.say("you are kind")
    await settle()
    assert service.store.affinity(0.3) > 0.3
    again = drive(memory=service)
    await settle()
    await again.silence(20)
    assert again.of("mood")[-1]["affinity"] == 0.35
    await again.session.client_message({"type": "memory_delete_all"})
    await again.silence(20)
    assert again.of("mood")[-1]["affinity"] == 0.3 and service.store.all() == []


async def test_switched_off_means_none_of_it(drive, tmp_path):
    service = memory(tmp_path, "my dog is milo")
    d = drive(memory=service, memory_enabled=False)
    await settle()
    await d.say("who is my dog")
    await d.session.close()
    assert not d.of("memories") and not d.of("memory_used") and "milo" not in prompt(d)
    assert not service.extractor.calls


async def test_the_log_records_memory(drive, tmp_path):
    d = drive(memory=memory(tmp_path, "my dog is milo"))
    await settle()
    await d.say("who is my dog")
    await d.session.client_message({"type": "client_timing", "turn_id": 1, "response_ms": 500})
    await d.silence(60)
    record = json.loads(d.log_path.read_text().splitlines()[0])
    assert record["memories_used"] == 1 and record["memory_ms"] >= 0


async def test_a_follow_up_she_did_not_ask_is_kept(drive, tmp_path):
    service = memory(tmp_path, **{"job interview": "How did the interview go?"})
    d = drive(memory=service)
    await settle()
    await d.say("hello")  # she answers "Sure."
    assert service.store.due(date.today())
    d.llm.tokens = ["How did the interview go?"]
    await d.say("and then")
    assert "How did the interview go?" in prompt(d) and not service.store.due(date.today())


async def test_delete_while_she_is_thinking_answers_again_without_it(drive, tmp_path):
    service = memory(tmp_path, "my dog is milo")
    d = drive(memory=service)
    await settle()
    d.llm.stall = True
    await d.say("who is my dog")
    assert "milo" in prompt(d)
    d.llm.stall = False
    await d.session.client_message({"type": "memory_delete", "id": 1})
    await settle()
    assert len(d.llm.calls) == 2 and "milo" not in prompt(d) and d.playback.audio
    assert [t["content"] for t in d.session.history.messages("x")][-3:] == ["who is my dog", "Sure.", "x"]
    await service.save()
    assert not service.extractor.calls


async def test_delete_while_she_is_saying_it_stops_her(drive, tmp_path):
    service = memory(tmp_path, "my dog is milo")
    d = drive(memory=service)
    await settle()
    d.playback.hold = True
    await d.say("who is my dog")
    assert d.playback.audio and not d.playback.flushed
    await d.session.client_message({"type": "memory_delete", "id": 1})
    await settle()
    assert d.playback.flushed and len(d.llm.calls) == 1
    assert d.of("state")[-1]["value"] == "listening"
