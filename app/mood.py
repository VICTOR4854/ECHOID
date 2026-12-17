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


from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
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



def context(tz="", gap=None, *, now=None):
    try:
        if not tz or len(tz)>64 or not re.fullmatch(r"[A-Za-z0-9_+/-]+", tz):
            raise ValueError
        zone=ZoneInfo(tz)
    except (ValueError, ZoneInfoNotFoundError, TypeError):
        zone=_MYT
        tz="Asia/Kuala_Lumpur"
    local=(now or datetime.now(timezone.utc)).astimezone(zone)
    day, mood, style=_WEEK[local.weekday()]
    periods=[(5,15,"Sleepy, quietly philosophical"),(9,40,"Groggy and dry"),
             (12,95,"Alert and focused"),(15,55,"Relaxed after lunch"),
             (18,75,"Restless and witty"),(23,65,"Warm and chatty"),(24,15,"Sleepy and reflective")]
    _,energy,tone=next(row for row in periods if local.hour<row[0])
    absence=""
    if gap is not None and gap>=30:
        absence=f" Last exchange about {gap//1440} days ago." if gap>=2880 else (
            f" Last exchange about {gap//60} hours ago." if gap>=120 else " Returning after a break.")
    return dict(day=day,daily_mood=mood,energy=energy,tz=tz,
        date=local.strftime("%d %B %Y"),clock=local.strftime("%I:%M %p").lstrip("0"),
        style=style+" "+tone+"."+absence)


def clock_answer(text, ctx):
    """Only handle standalone clock questions; leave compound requests to Groq."""
    q=" ".join(text.casefold().replace("’","'").split()).strip(" ?!.,？。！")
    time_questions={"what time is it","what time is it now","what's the time",
        "what is the time","what's the time now","what is the time now","time now",
        "current time","what time is it right now","现在几点","现在几点了","sekarang pukul berapa","pukul berapa sekarang"}
    date_questions={"what day is it","what day is it today","what day is today",
        "what's the date","what is the date today","what's today's date","what is today's date",
        "what's the date today","今天几号","今天星期几","hari ini hari apa"}
    if q in time_questions:
        return f"{ctx['clock']} ({ctx['tz']})."
    if q in date_questions:
        return f"{ctx['day']}, {ctx['date']}."
    return None


def daily_system_prompt(system, messages=(), *, now=None, ctx=None):
    c=ctx or context(now=now)
    recent=[]
    for m in list(messages)[-8:]:
        item=m if isinstance(m,dict) else vars(m)
        if item.get("role")=="assistant":
            recent.append(detect_mood(item.get("content")))
    cues=", ".join(v for v in recent[-2:] if v!="neutral")
    return (f"{system}\n\nServer clock: {c['day']}, {c['date']}, {c['clock']} ({c['tz']}). "
            f"Style: {c['daily_mood']}, simulated energy {c['energy']}%. {c['style']} "
            f"Recent tones: {cues or 'neutral'}. "
            "Use time only when relevant. Let previous tones fade. Never guilt visitors about absence. "
            "Do not assume visitors are Victor. Be supportive on serious topics. "
            "Give complete answers regardless of energy. Use at most one text emoticon.")


def with_mood(response, ctx=None):
    c=ctx or context()
    return {**response, "mood": detect_mood(response.get("reply","")),
            **{key:c[key] for key in ("day","daily_mood","energy","tz")}}
