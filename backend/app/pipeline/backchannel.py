"""Anima's listening sounds, spoken once per session so playing one costs no wait."""

from app.types import AudioChunk, Tts, TtsDone

TEXTS = ("Mm-hmm.",)


async def make_clips(tts: Tts, texts: tuple[str, ...] = TEXTS) -> list[bytes]:
    clips = []
    for text in texts:
        stream = await tts.open()
        await stream.send(text, True)
        pcm = bytearray()
        async for event in stream.events():
            if isinstance(event, AudioChunk):
                pcm += event.pcm
            elif isinstance(event, TtsDone):
                break
        clips.append(bytes(pcm))
    return clips
