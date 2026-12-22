"""What the mood changes: what Anima says, how she sounds, and when she cuts in."""

from app.emotion.state import BASELINE, Mood, clamp


def describe(mood: Mood) -> str:
    pleasure, arousal, dominance = mood.values
    pleasure -= BASELINE[0]  # judged from her usual self, so up and down count alike
    if pleasure < -0.5:
        feeling = "hurt and low"
    elif pleasure < -0.2:
        feeling = "a little hurt or down"
    elif pleasure > 0.5:
        feeling = "delighted"
    elif pleasure > 0.2:
        feeling = "warm and content"
    else:
        feeling = "even"
    energy = "lively" if arousal > 0.4 else "quiet" if arousal < -0.2 else "relaxed"
    stance = " You lead the conversation a bit more." if dominance > 0.3 else (
        " You hold back and listen more." if dominance < -0.3 else "")
    bond = "close to" if mood.affinity > 0.6 else "still getting to know" if mood.affinity < 0.45 else "friendly with"
    return (
        f"Your current mood: you feel {feeling} and {energy}, and you are {bond} the user.{stance} "
        "Let this colour your tone without naming it. Never be hostile or make the user feel guilty."
    )


def style(mood: Mood) -> dict:
    """Voice settings for one reply. Angry and scared voices are never used."""
    pleasure, arousal, _ = mood.values
    pleasure -= BASELINE[0]
    if pleasure > 0.3 and arousal > 0.4:
        emotion = "excited"
    elif pleasure < -0.2:
        emotion = "sad"
    elif pleasure > 0.2:
        emotion = "content"
    elif arousal < -0.2:
        emotion = "calm"
    else:
        emotion = "neutral"
    return {"emotion": emotion, "speed": round(clamp(1 + 0.15 * arousal, 0.9, 1.15), 2)}


def cut_in_after(mood: Mood, base_s: float) -> float:
    """Sooner when energised, later when calm: half to one and a half times the base."""
    return base_s * (1 - 0.5 * clamp(mood.values[1]))
