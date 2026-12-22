from datetime import date

import pytest

from app.config import BACKEND_DIR
from app.memory.embed import Embedder
from app.memory.store import MemoryStore
from tests.fake_memory import FakeEmbedder

MODEL = BACKEND_DIR / "models" / "minilm"
embed = FakeEmbedder().embed


def store(tmp_path):
    return MemoryStore(str(tmp_path / "m.db"))


def add(s, text, **extra):
    fields = {"kind": "fact", "feeling": None, "follow_up": None, "due": None} | extra
    return s.add(text=text, vector=embed(text), **fields)


def test_memories_survive_reopening(tmp_path):
    first = add(store(tmp_path), "dog named milo")
    add(store(tmp_path), "hates mornings")
    s = store(tmp_path)
    assert [m.text for m in s.all()] == ["dog named milo", "hates mornings"]
    assert [m.id for m in s.search(embed("my dog milo"), 3, 0.3)] == [first]
    s.update(first, kind="fact", text="dog named rex", feeling=None, follow_up=None, due=None, vector=embed("dog named rex"))
    assert store(tmp_path).search(embed("rex"), 3, 0.3)[0].text == "dog named rex"
    s.delete(first)
    assert [m.text for m in store(tmp_path).all()] == ["hates mornings"]


def test_follow_ups_are_due_once(tmp_path):
    s = store(tmp_path)
    due = add(s, "interview", kind="event", follow_up="how did it go", due="2026-12-20")
    add(s, "party", kind="event", follow_up="was it fun", due="2026-12-30")
    assert [m.id for m in s.due(date(2026, 12, 21))] == [due]
    s.mark_asked([due])
    assert s.due(date(2026, 12, 21)) == []


def test_affinity_persists_and_delete_all_resets_it(tmp_path):
    s = store(tmp_path)
    s.set_affinity(0.7)
    add(s, "x")
    assert store(tmp_path).affinity(0.3) == 0.7
    s.delete_all()
    assert s.all() == [] and s.affinity(0.3) == 0.3


@pytest.mark.skipif(not (MODEL / "model.onnx").exists(), reason="run scripts/fetch_embedder.sh")
def test_real_model_finds_different_wording():
    real = Embedder(str(MODEL))
    dog, mornings = real.embed("The user's dog is named Milo."), real.embed("The user hates mornings.")
    asked = real.embed("what's my puppy called")
    assert dog @ asked > 0.3 > mornings @ asked
