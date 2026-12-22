from app.pipeline.chunker import ClauseChunker


def test_cuts_at_clause_boundary():
    c = ClauseChunker()
    assert c.push("Well hello there, ") == ["Well hello there, "]
    assert c.push("it costs 3.") == []
    assert c.push("5 dollars. Ok") == ["it costs 3.5 dollars. "]
    assert c.flush() == "Ok"


def test_tiny_clause_waits():
    assert ClauseChunker().push("Oh, ") == []


def test_flush_empty_is_none():
    assert ClauseChunker().flush() is None
