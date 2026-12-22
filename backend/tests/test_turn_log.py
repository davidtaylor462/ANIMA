import json

from app.telemetry.turn_log import TurnLog, TurnTimer


def test_stages_ms_after_speech_end():
    t = TurnTimer(1, speech_end=10.0)
    t.mark("turn_confirmed", 10.3)
    t.mark("turn_confirmed", 11.0)
    assert t.stages() == {"turn_confirmed": 300}


async def test_writes_one_json_line_per_record(tmp_path):
    log = TurnLog(str(tmp_path / "logs" / "turns.jsonl"))
    await log.write({"turn_id": 1})
    await log.write({"turn_id": 2})
    lines = (tmp_path / "logs" / "turns.jsonl").read_text().splitlines()
    assert [json.loads(line)["turn_id"] for line in lines] == [1, 2]
