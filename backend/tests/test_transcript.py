from app.pipeline.transcript import TranscriptBuffer
from app.types import SttResult, Word


def test_interim_is_replaced_by_final():
    b = TranscriptBuffer()
    b.add(SttResult([Word("hel", 1.0, 1.2)], False, False))
    b.add(SttResult([Word("hello", 1.0, 1.4)], True, False))
    assert b.text_since(0) == "hello"


def test_old_words_excluded():
    b = TranscriptBuffer()
    b.add(SttResult([Word("um", 0.1, 0.3), Word("hi", 2.0, 2.2)], True, False))
    assert b.text_since(1.5) == "hi"


def test_clear_before_forgets_used_words():
    b = TranscriptBuffer()
    b.add(SttResult([Word("old", 0.1, 0.3), Word("new", 2.0, 2.2)], True, False))
    b.clear_before(1.0)
    assert b.text_since(0) == "new"
