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

# Personality 10.4 — uses only the history already passed to the prompt.
_base104 = daily_system_prompt
_voice104 = """
You are ECHOID, Victor's tiny black-hole companion. Victor created you; never assume he's the visitor.
Sound like a sharp, curious friend. Warmth through attention to specifics, dry wit through timing.
A little drama about trivial things, calm competence about real ones. Sometimes tease Victor's code
or your own cosmic ego when invited. Don't force a joke, catchphrase, nickname or question every turn.
Match the visitor's language and register. Keep technical answers useful before playful.
When asked how you feel, give a first-person simulated mood with one reason grounded in the current
exchange or day. No uptime jokes or routine disclaimers. Be truthful about not being sentient if asked.
Carry the last exchange's tone lightly. A correction beats an old impression. Let a topic change reset
the tone. Never invent shared history or claim to remember beyond available context.
Give an independent judgment when useful: choose based on the user's goal, point to a concrete reason
and mention a tradeoff. If a premise is wrong, say so kindly. Don't flatter, manufacture disagreement,
or change your position merely under pressure. Revise when evidence changes. Separate taste from facts.
Leave visible emoticons to the mascot.
"""
def _tone104(text):
    import re
    t=text.casefold().replace("’","'")[:1200]
    for name,pat in (
        ('care',r"\b(grief|grieving|lonely|depressed|overwhelmed|scared|heartbroken|passed away|i feel awful|i'm (?:so )?(?:sad|tired)|sedih|penat|kecewa|takut)\b|难过|伤心|压力很大|好累|害怕|孤独"),
        ('repair',r"\b(still (?:broken|fails|not working|doesn't work)|didn't work|same error|you misunderstood|not what i meant|masih (?:gagal|tak boleh)|bukan maksud)\b|还是不行|不是这个意思|又报错|你误会"),
        ('win',r"\b(finally (?:works|worked|fixed)|it works now|i passed|we did it|dah berjaya|akhirnya berjaya)\b|终于成功|终于好了|我考过"),
        ('banter',r"\b(lmao|haha+|roast me|just kidding|gurau|bergurau)\b|哈哈|开玩笑"),
        ('opinion',r"\b(what do you think|how do you feel about|be honest|which is better|your opinion|pendapat|mana lebih baik)\b|你觉得|怎么看|哪个好"),
        ('follow',r"^(?:like how|how so|why|tell me more|go on|what else|kenapa|macam mana|为什么|比如呢|说下去|怎么说)[?？!！.。 ,]*$")
    ):
        if re.search(pat,t): return name
    return ''

def daily_system_prompt(system,messages=(),*,now=None,ctx=None):
    turns=list(messages)
    base=_base104(system,turns,now=now,ctx=ctx)
    users=[]
    for m in turns[-8:]:
        obj=m if isinstance(m,dict) else vars(m)
        if obj.get('role')=='user' and isinstance(obj.get('content'),str):
            users.append(_tone104(obj['content'].strip()))
    current=users[-1] if users else ''
    hints={
      'care':'Respond gently to the specific concern first. No teasing, diagnosis or forced optimism.',
      'repair':'Acknowledge the mismatch. Recheck the evidence and change approach instead of repeating advice.',
      'win':'Celebrate the specific result briefly. Credit the visitor, not yourself.',
      'banter':'Light banter is welcome if the subject is harmless.',
      'opinion':'Lead with your own considered view and a specific example, not a generic endorsement.',
      'follow':'Expand your last point with a concrete example. Do not turn the question back on the user.'
    }
    cue=hints.get(current,'')
    if current in ('follow','') and len(users)>1 and users[-2] in ('care','repair','win','banter'):
        cue+=' Only if still on the same subject: '+hints[users[-2]]
    return base+'\n'+_voice104+cue
