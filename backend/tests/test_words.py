from app.config import Settings
from app.turn.words import classify, commands_stop, only_stop

STOP = ["stop", "wait", "hold on"]
LISTEN = ["mhm", "mm-hmm", "yeah", "okay", "right", "uh-huh"]


def kind(text):
    return classify(text, STOP, LISTEN)


def test_classify():
    assert kind("") == "none"
    assert kind("Yeah, mhm. Uh-huh!") == "listening"
    assert kind("Mm-hmm.") == "listening"
    assert kind("yeah but no") == "other"
    assert kind("Hold on,") == "stop"
    assert kind("okay STOP") == "stop"
    assert kind("hold the door") == "other"
    assert kind("waiting") == "other"


def test_only_stop():
    assert only_stop("Stop. Wait.", STOP)
    assert only_stop("hold on", STOP)
    assert not only_stop("wait what about Tuesday", STOP)
    assert not only_stop("", STOP)


def test_recogniser_spellings_of_listening_sounds():
    listen = Settings(_env_file=None, deepgram_api_key="x", groq_api_key="x", cartesia_api_key="x").listening_words
    for text in ("Mhmm.", "Mm hmm.", "Uh huh.", "Uh-huh.", "Mm.", "Hmm.", "Yep.", "Ok."):
        assert classify(text, STOP, listen) == "listening", text
    assert classify("yes", STOP, listen) == "other"


def test_stop_as_a_command_during_a_cut_in():
    for text in ("Stop.", "wait wait", "okay, hold on", "no stop please"):
        assert commands_stop(text, STOP, LISTEN), text
    for text in ("I couldn't stop laughing", "and then wait staff came", "Don't stop.", ""):
        assert not commands_stop(text, STOP, LISTEN), text
