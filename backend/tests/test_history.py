from app.pipeline.history import History, heard_text
from app.types import Word


def test_heard_text_subtracts_buffer():
    w = [Word("one", 0, 0.4), Word("two", 0.4, 0.8), Word("three", 0.8, 1.2)]
    assert heard_text(w, 48000, 100) == "one two"  # 1.0 s sent, 0.9 s heard
    assert heard_text(w, 0, 100) == ""


def test_history_pending_is_not_stored():
    h = History()
    assert h.messages("hi")[-1] == {"role": "user", "content": "hi"} and len(h.messages()) == 1


def test_empty_reply_is_not_stored_and_user_can_be_popped():
    h = History()
    h.add_user("a")
    h.add_assistant("")
    assert h.pop_user() == "a" and len(h.messages()) == 1
