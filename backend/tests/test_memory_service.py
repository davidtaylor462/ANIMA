import asyncio
from datetime import date, timedelta
from types import SimpleNamespace

from app.memory.extract import Change, GroqExtractor, parse
from app.memory.service import MemoryService
from app.memory.store import MemoryStore
from app.types import ProviderError
from tests.fake_memory import FakeEmbedder, FakeExtractor

TODAY = date(2026, 12, 21)


def change(text, id=None, **extra):
    return Change(id=id, **({"kind": "fact", "text": text, "feeling": None, "follow_up": None, "due": None} | extra))


def service(tmp_path, *changes):
    return MemoryService(
        MemoryStore(str(tmp_path / "m.db")), FakeEmbedder(), FakeExtractor(*changes), threshold=0.3, top_k=3, save_every=4
    )


def texts(s):
    return [m.text for m in s.store.all()]


def test_parse_reads_changes_and_defaults_the_due_date():
    got = parse(
        '{"memories": [{"id": null, "kind": "event", "text": "Interview", "feeling": "anxious",'
        ' "follow_up": "How did it go?", "due": null}, {"id": 3, "kind": "nonsense", "text": "Cat"}, {"text": ""}, 5]}',
        TODAY,
    )
    assert [(c.id, c.kind, c.text) for c in got] == [(None, "event", "Interview"), (3, "fact", "Cat")]
    assert got[0].due == (TODAY + timedelta(days=1)).isoformat() and got[0].feeling == "anxious"
    assert parse("not json", TODAY) == [] and parse('{"memories": 4}', TODAY) == []


def test_sensitive_things_are_dropped():
    secrets = ["My password is hunter2", "Card 4111 1111 1111 1111", "PIN 4821", "SSN 123-45-6789", "passcode abc"]
    body = ",".join(f'{{"kind": "fact", "text": "{t}"}}' for t in secrets + ["Born in 1990"])
    assert [c.text for c in parse(f'{{"memories": [{body}]}}', TODAY)] == ["Born in 1990"]


async def test_extractor_sends_date_turns_and_known_memories():
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"memories": []}'))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    known = SimpleNamespace(id=7, kind="fact", text="Dog named Milo")
    assert await GroqExtractor("k", "m", client=client).extract([("Hi", "I moved")], [known], TODAY) == []
    said = calls[0]["messages"][-1]["content"]
    assert "2026-12-21" in said and "I moved" in said and "7" in said and "Dog named Milo" in said


async def test_saves_every_four_turns(tmp_path):
    s = service(tmp_path, change("dog named milo"))
    assert [s.add_turn("", f"turn {i}") for i in range(4)] == [False, False, False, True]
    await s.save()
    assert texts(s) == ["dog named milo"] and [t[1] for t in s.extractor.calls[0][0]] == ["turn 0", "turn 1", "turn 2", "turn 3"]
    await s.save()
    assert len(s.extractor.calls) == 1  # nothing left unread


async def test_updates_known_memories_and_near_duplicates(tmp_path):
    s = service(tmp_path, change("lives in lisbon"))
    s.add_turn("", "I live in Lisbon")
    await s.save()
    first = s.store.all()[0].id
    s.extractor.changes = [change("lives in porto", id=first)]
    s.add_turn("", "I moved, I live in porto now")
    await s.save()
    assert texts(s) == ["lives in porto"]
    s.extractor.changes = [change("Lives in Porto.")]
    s.add_turn("", "porto")
    await s.save()
    assert texts(s) == ["Lives in Porto."]
    s.extractor.changes = [change("a cat", id=999)]  # an id it was never shown
    s.add_turn("", "cat")
    await s.save()
    assert len(texts(s)) == 2


async def test_a_failed_save_keeps_the_turns_and_waits_out_a_limit(tmp_path):
    s = service(tmp_path, change("dog"))
    s.extractor.error = ProviderError("llm", "rate limited", 120)
    s.add_turn("", "dog")
    await s.save()
    s.extractor.error = None
    await s.save()
    assert len(s.extractor.calls) == 1 and texts(s) == []  # still blocked
    s._blocked_until = 0
    await s.save()
    assert texts(s) == ["dog"]


async def test_delete_during_a_save_wins(tmp_path):
    s = service(tmp_path, change("dog named milo"))
    s.add_turn("", "my dog is milo")
    await s.save()
    changed = []
    s.listeners.add(lambda: changed.append(True))
    s.extractor.gate = asyncio.Event()
    s.extractor.changes = [change("dog named milo")]
    s.add_turn("", "milo again")
    saving = asyncio.create_task(s.save())
    await asyncio.sleep(0.02)
    await s.delete(s.store.all()[0].id)
    s.extractor.gate.set()
    await saving
    await s.save()
    assert texts(s) == [] and changed


def test_sensitive_things_are_dropped_however_they_are_written():
    secrets = [
        "Card 4111  1111  1111  1111", "Card 4111.1111.1111.1111", "Card 4111–1111–1111–1111",
        "Card is four one one one, one one one one, two two two two", "Card 4111 1111 and then 1111 1111",
        "DNI is 12345678Z", "National Insurance number is QQ 12 34 56 C", "Passport number is X1234567",
        "The user's passwords are hunter2 and letmein", "Bank login is hunter2", "Passphrase is correct horse",
        "Card security code is 123", "Wifi key is hunter2",
    ]
    fine = ["The user likes to pin recipes", "Flies to Rome on 2026-12-25", "Born in 1990", "Has one or two cats"]
    body = ",".join(f'{{"kind": "fact", "text": "{t}"}}' for t in secrets + fine)
    assert [c.text for c in parse(f'{{"memories": [{body}]}}', TODAY)] == fine


async def test_delete_while_the_result_is_being_stored_does_not_bring_it_back(tmp_path):
    s = service(tmp_path, change("dog named milo"))
    s.store.add("fact", "my dog is milo", None, None, None, s.embedder.embed("my dog is milo"))
    s.add_turn("", "my dog milo")
    s.embedder.delay = 0.05
    saving = asyncio.create_task(s.save())
    while not s.extractor.calls:
        await asyncio.sleep(0.005)
    await asyncio.sleep(0.01)  # now embedding the result
    await s.delete(1)
    await saving
    assert texts(s) == []
