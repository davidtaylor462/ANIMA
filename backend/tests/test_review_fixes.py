from app.types import SttResult, Word


def final(d, text, end, from_finalize=False):
    words = [Word(w, end - 0.1, end) for w in text.split()]
    d.stt.results.put_nowait(SttResult(words, True, from_finalize, end))


async def test_words_already_final_need_no_finalize_reply(drive):
    d = drive()
    d.stt.stall = True
    await d.speak(10)
    final(d, "hello", 0.45)
    await d.silence(5)
    assert d.llm.calls and d.llm.calls[0][-1]["content"] == "hello"


async def test_a_late_reply_to_an_earlier_finalize_does_not_end_the_wait(drive):
    d = drive()
    d.stt.stall = True
    await d.speak(30)
    final(d, "I", 0.2)
    await d.silence(5)
    final(d, "", 0.2, from_finalize=True)  # stale: covers only the start
    await d.silence(1)
    assert not d.llm.calls
    final(d, "agree", 0.95, from_finalize=True)
    await d.silence(1)
    assert d.llm.calls[0][-1]["content"] == "I agree"


async def test_a_wordless_turn_is_not_a_false_end(drive):
    d = drive()
    await d.speak(10)      # a cough: no words
    await d.silence(10)
    await d.say("hello")
    assert d.of("timings")[-1]["false_turn_ends"] == 0
