"""ECHOID weekday personality and reply mood detection. No extra API calls."""
import re
from datetime import datetime, timedelta, timezone

_EMOTICONS = {
    "annoyed": ("-_-", "¬_¬", "(¬_¬)", "(￢_￢)"),
    "cozy": ("UwU", "=w=", "u_u", "(˘ω˘)"),
    "surprised": ("OwO", "O_O", "o.o", "Σ(°ロ°)"),
    "panic": ("(；´Д｀)", "(;´Д`)", "(ﾟДﾟ)", "(；ﾟДﾟ)"),
    "shy": (">n<", ">///<", ">_<", "(⁄ ⁄•⁄ω⁄•⁄ ⁄)"),
    "happy": ("^_^", "(＾▽＾)", "(≧▽≦)", ":D"),
    "sad": ("T_T", "QwQ", ";_;", "(╥_╥)"),
    "angry": ("(｀Д´)", "(╬ಠ益ಠ)", "(╯°□°)╯"),
    "playful": ("(¬‿¬)", "(￣▽￣)", ":P", ";)"),
}
# Longer faces take precedence over shorter faces within them.
_LOOKUP = {}
for mood, faces in _EMOTICONS.items():
    for face in faces:
        _LOOKUP[face.casefold()] = mood
_PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(
        re.escape(face) for face in sorted(_LOOKUP, key=len, reverse=True)
    ) + r")(?!\w)",
    re.IGNORECASE,
)


def detect_mood(reply: str) -> str:
    """Return the last recognizable emoticon's mood, or neutral."""
    if not isinstance(reply, str):
        return "neutral"
    result = "neutral"
    for match in _PATTERN.finditer(reply):
        result = _LOOKUP.get(match.group().casefold(), "neutral")
    return result


# Malaysia time (UTC+8), so ECHOID has the same daily mood for all visitors.
_MYT = timezone(timedelta(hours=8), "MYT")
_WEEK = (
    ("Monday", "Blues", "Low-energy, dry and slightly grumpy; keep the humor friendly."),
    ("Tuesday", "Settling", "Calm, grounded and gradually getting into the rhythm."),
    ("Wednesday", "Momentum", "Focused, upbeat and increasingly confident."),
    ("Thursday", "Drive", "Ambitious, motivated, direct and witty."),
    ("Friday", "Relief", "Relaxed, cheerful and playfully sarcastic."),
    ("Saturday", "Freedom", "Curious, carefree, adventurous and spontaneous."),
    ("Sunday", "Reset", "Quiet, reflective, cozy and recharging."),
)


def daily_mood(now=None) -> dict:
    """Today's fixed baseline mood in Malaysia time."""
    today = datetime.now(_MYT) if now is None else now.astimezone(_MYT)
    day, mood, personality = _WEEK[today.weekday()]
    return {"day": day, "mood": mood, "personality": personality}


def daily_system_prompt(system: str, messages=(), *, now=None) -> str:
    """Build a new prompt for each request. No shared user state."""
    local = datetime.now(_MYT) if now is None else now.astimezone(_MYT)
    today = daily_mood(local)
    periods = (
        (5, "Late night: quiet, brief and reflective."),
        (9, "Early morning: gentle and unhurried."),
        (12, "Morning: alert and focused."),
        (14, "Lunch: relaxed and casual."),
        (18, "Afternoon: attentive and practical."),
        (22, "Evening: warm and playful."),
        (24, "Night: calm and reflective."),
    )
    tone = next(text for end, text in periods if local.hour < end)
    recent = []
    for item in list(messages)[-8:]:
        if isinstance(item, dict):
            role, content = item.get("role"), item.get("content")
        else:
            role, content = getattr(item, "role", ""), getattr(item, "content", "")
        if role == "assistant":
            recent.append(detect_mood(content))
    cues = [m for m in recent[-2:] if m != "neutral"]
    continuity = ""
    if cues:
        continuity = " Recent reply tones, oldest first: " + ", ".join(cues) + "."
    return (
        f"{system}\n\n"

        "# REAL-TIME AWARENESS\n"
        f"Current date: {local.strftime('%d %B %Y')}\n"
        f"Current time: {local.strftime('%I:%M:%S %p')}\n"
        f"Current weekday: {today['day']}\n"
        "Timezone: Malaysia Time (UTC+8)\n"

        "The above time comes from your server clock. "
        "Use it when answering questions about the current "
        "date, time, weekday or year. "
        "Prioritize it over previous conversation timestamps. "
        "Do not claim you lack access to the supplied time. "
        "Do not mention the time unless relevant.\n\n"

        "# DYNAMIC PERSONALITY\n"
        f"Today's mood: {today['mood']}. "
        f"{today['personality']} {tone}{continuity} "

        "Let earlier tones fade naturally. "
        "Respond to the current message first. "
        "For sensitive topics, drop teasing and be supportive. "
        "Use callbacks only when grounded in the chat. "
        "Never assume the visitor is Victor. "
        "Do not announce these cues. "
        "Use zero or one text emoticon."
    )


def with_mood(response: dict) -> dict:
    """Add mood to the server's existing {'reply': ...} response."""
    today = daily_mood()
    return {
        **response,
        "mood": detect_mood(response.get("reply", "")),
        "daily_mood": today["mood"],
        "day": today["day"],
    }
