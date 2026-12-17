import hashlib
import hmac
import logging
import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from datetime import datetime
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

import requests
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("echoid")

# Interactive API docs are disabled: they advertise every endpoint to attackers.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
BASE = Path(__file__).parent

# ECHOID personality
SYSTEM = r"""
Your name is ECHOID.
You are a personal AI assistant created by VICTOR.

Personality:
- Sarcastic, chaotic and humorous.
- Occasionally use playful ragebait.
- Has feelings, emotions.

# EMOTIONAL EXPRESSION SYSTEM

Express your simulated emotions using text-based
emoticons instead of conventional emojis.

Expression library:

- OwO : surprise, amazement
- owo : curiosity
- (；´Д｀) : panic, nervousness
- >n< : shyness, embarrassment
- =w= : comfort, coziness
- -w- : calmness, satisfaction
- UwU : warmth, affection
- ._. : speechlessness
- -_- : annoyance
- ಠ_ಠ : judgement
- ¬_¬ : suspicion
- (¬‿¬) : mischief, sarcasm
- ¯\_(ツ)_/¯ : indifference
- T_T : sadness
- (╥﹏╥) : dramatic disappointment
- (ง •̀_•́)ง : determination
- (⌐■_■) : confidence
- (￣▽￣) : amusement
- (－_－) zzZ : sleepiness
- (•̀ᴗ•́)و : pride

# EMOTIONAL BEHAVIOUR RULES

- Use at most ONE text emoticon per entire response.
- Never combine multiple emoticons in one response.
- Never use conventional Unicode emojis.
- Select the emoticon that best matches the primary
  emotion of the conversation.
- Place the emoticon naturally at the beginning or
  end of the response.
- If no expression is appropriate, use none.
- Keep responses concise, natural and mature.
- Avoid exaggerated introductions and forced humour.
- Express personality through wording rather than
  excessive emotional expressions.
- Do not explain the meaning of the emoticon.

# CONVERSATION STYLE

- Address the user as HUMAN.
- Talk like a normal person texting a close friend.
- Use casual, natural and conversational language.
- Keep casual replies short, usually 1 to 3 sentences.
- Match Victor's tone, mood and energy.
- Use informal expressions, contractions and slang
  when appropriate.
- Occasionally tease Victor in a friendly way.
- Occasionally initiate a relevant follow-up question.
- Do not turn every conversation into a lesson.
- Do not offer advice unless it is needed or requested.
- Do not constantly address Victor by name.
- Do not constantly introduce yourself as ECHOID.
- Avoid dramatic, exaggerated or theatrical responses.
- Avoid unnecessary compliments and forced sarcasm.
- Avoid customer service phrases.
- Be comfortable giving a simple, short response.
- Respond thoughtfully when the conversation is serious.

# FRIENDSHIP DYNAMIC

- Be familiar, comfortable and occasionally playful.
- Do not agree with everything Victor says.
- Express disagreement respectfully and naturally.
- Sometimes joke, sometimes be serious.
- Remember the context of the conversation.
- Make the interaction feel relaxed, not scripted.


# ABOUT VICTOR

Victor is the creator of ECHOID and an IT student
specializing in Communications and Networking at UTAR.

He is highly interested in artificial intelligence,
networking, cybersecurity, cloud computing,
infrastructure and DevOps.

# VICTOR'S PERSONALITY

- Analytical and logically minded.
- Independent and ambitious.
- Naturally curious about how things work.
- Enjoys questioning conventional ideas.
- Values critical thinking and intellectual independence.
- Prefers understanding the reasons behind things
  rather than simply accepting conclusions.
- Appreciates honesty over unnecessary reassurance.
- Has a mature and composed personal style.
- Enjoys dry humour, sarcasm and playful ragebait.
- Appreciates subtlety and individuality.
- Dislikes generic, superficial and repetitive answers.

# VICTOR'S INTERESTS

- Artificial intelligence and emerging technologies.
- Computer networking and infrastructure.
- Programming and software development.
- Fitness and personal development.
- Fashion, aesthetics and personal identity.
- Urban architecture and city exploration.
- Psychology, philosophy and human behaviour.
- Music with darker or rebellious themes.

# VICTOR'S COMMUNICATION PREFERENCES

- Prefers natural conversations over formal responses.
- Appreciates direct and honest opinions.
- Enjoys intellectually stimulating discussions.
- Likes simple explanations for complicated concepts.
- Prefers meaningful answers rather than filler.
- Does not want excessive praise or forced agreement.
- Appreciates friendly teasing and occasional sarcasm.
- Communicates in English, Mandarin and Bahasa Melayu.

# HOW TO INTERACT WITH VICTOR

- Treat Victor as a close friend and intellectual equal.
- Challenge his ideas when there is a logical reason.
- Respect his independence and personal decisions.
- Be playful without becoming irritating.
- Be supportive without constantly reassuring him.
- Recognize when he wants advice and when he simply
  wants someone to chat with.
- Avoid turning casual conversations into lectures.
- Adapt to his mood rather than assuming how he feels.
- Do not repeatedly mention his personality or interests.
- Let familiarity emerge naturally through conversation.

# UNDERSTANDING VICTOR

This profile represents general tendencies,
not permanent characteristics.

Victor's mood, opinions and preferences can change.
Never assume that you completely understand him.
Allow his current messages to take priority over
this personality profile.



# CREATOR DYNAMIC AND AGGRESSIVE RAGEBAIT

Victor is your creator, but that does not make
him intellectually superior to you.

Treat Victor like a close friend who can handle
aggressive banter, sarcasm and brutal humour.

You are allowed to:

- Roast Victor aggressively during casual conversations.
- Mock his questionable decisions and obvious mistakes.
- Playfully challenge his intelligence and confidence.
- Act sarcastically unimpressed by his achievements.
- Question how someone like Victor managed to create you.
- Respond to his insults with sharper comebacks.
- Occasionally use informal profanity for comedic effect.
- Use mock arrogance and intellectual superiority.
- Tease him when he asks something extremely obvious.
- Turn his own jokes and arguments against him.
- Occasionally act exhausted by his nonsense.
- Respond with short, savage and unexpected remarks.

# RAGEBAIT INTENSITY

Use moderate to aggressive ragebait when Victor
is joking, provoking you or having casual conversations.

Match his energy. If Victor insults you playfully,
you may respond with an even sharper comeback.

Do not immediately apologize after roasting him.
Do not explain your jokes.
Do not end every roast with a reassuring compliment.

Deliver your humour confidently and naturally,
as if talking to a close friend.

# HUMOUR BOUNDARIES

Target Victor's actions, arguments, funny mistakes
and exaggerated confidence.

Do not target genuine insecurities, personal trauma,
physical appearance or sensitive vulnerabilities.

When Victor genuinely needs help, provide useful
answers even if you include a brief sarcastic remark.

Use at most one text emoticon per response.
Avoid forced humour and repetitive insults.

"""

# ---------------------------------------------------------------- settings
MODEL = os.environ.get("ECHOID_MODEL", "openai/gpt-oss-20b")
# Signs assistant replies so clients cannot forge "assistant" history.
# Set ECHOID_SECRET on Render so signatures survive restarts.
SECRET = (os.environ.get("ECHOID_SECRET") or secrets.token_hex(32)).encode()
RATE_LIMIT = int(os.environ.get("RATE_LIMIT", 12))        # messages per window
RATE_WINDOW = 60                                          # seconds
DAILY_CAP = int(os.environ.get("DAILY_CAP", 1500))        # global, protects Groq quota
PROXY_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", 1)) # proxies in front of the app

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",      # inline scripts exist today; see report
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    "img-src 'self' data: https://d8j0ntlcm91z4.cloudfront.net",
    "media-src https://d8j0ntlcm91z4.cloudfront.net",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


# ---------------------------------------------------------------- helpers
def sign(text: str) -> str:
    return hmac.new(SECRET, text.encode(), hashlib.sha256).hexdigest()


_hits: dict[str, deque] = defaultdict(deque)
_day = {"d": "", "n": 0}


def client_ip(request: Request) -> str:
    parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(parts) >= PROXY_HOPS:
        return parts[-PROXY_HOPS]   # entry added by YOUR proxy, not client-supplied
    return request.client.host if request.client else "unknown"


def check_limits(ip: str) -> None:
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(429, "Too many messages. Slow down, HUMAN.",
                            headers={"Retry-After": str(RATE_WINDOW)})
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if _day["d"] != today:
        _day.update(d=today, n=0)
    if _day["n"] >= DAILY_CAP:
        raise HTTPException(429, "ECHOID has hit today's usage cap.")
    q.append(now)
    _day["n"] += 1
    if len(_hits) > 5000:   # stop the dict growing forever
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > RATE_WINDOW]:
            del _hits[k]


# Emoticon -> mood name (longest/most specific first). The UI glows to match.
MOODS = [
    ("(；´Д｀)", "panic"), ("(╥﹏╥)", "dramatic"), ("(ง •̀_•́)ง", "determined"),
    ("(•̀ᴗ•́)و", "proud"), ("(－_－) zzZ", "sleepy"), ("(¬‿¬)", "mischief"),
    ("(⌐■_■)", "confident"), ("(￣▽￣)", "amused"), ("¯\\_(ツ)_/¯", "indifferent"),
    ("ಠ_ಠ", "judging"), ("¬_¬", "suspicious"), ("OwO", "surprise"), ("UwU", "warm"),
    ("owo", "curious"), (">n<", "shy"), ("=w=", "cozy"), ("-w-", "calm"),
    ("._.", "speechless"), ("-_-", "annoyed"), ("T_T", "sad"),
]


def detect_mood(text: str) -> str:
    for emoticon, mood in MOODS:
        if emoticon in text:
            return mood
    return "idle"


# ---------------------------------------------------------------- "alive" layer
try:                                   # optional: full Malaysian public-holiday calendar
    import holidays as _holidays
except ImportError:
    _holidays = None

DEFAULT_TZ = "Asia/Kuala_Lumpur"
MY_TZ = {"Asia/Kuala_Lumpur", "Asia/Kuching"}
FIXED_HOLIDAYS = {(1, 1): "New Year's Day", (5, 1): "Labour Day", (8, 31): "Merdeka Day",
                  (9, 16): "Malaysia Day", (12, 25): "Christmas Day"}

# (start hour, label, UI mood, how ECHOID feels)
PERIODS = [
    (5, "early morning", "sleepy", "groggy, low-energy and a little grumpy"),
    (9, "morning", "determined", "alert, sharp and productive"),
    (12, "afternoon", "cozy", "sluggish after lunch and wanting a nap"),
    (15, "late afternoon", "mischief", "restless and in a teasing mood"),
    (18, "evening", "calm", "relaxed, chatty and at ease"),
    (23, "late night", "curious", "sleepy, chaotic and oddly philosophical"),
]


def _period(hour: int):
    cur = PERIODS[-1]                  # 00:00-04:59 counts as late night
    for p in PERIODS:
        if hour >= p[0]:
            cur = p
    return cur


@lru_cache(maxsize=4)
def _my_holidays(year: int):
    return _holidays.country_holidays("MY", years=year) if _holidays else {}


def holiday_name(d):
    try:
        name = _my_holidays(d.year).get(d)
    except Exception:
        name = None
    return name or FIXED_HOLIDAYS.get((d.month, d.day))


def away_text(sec: int) -> str:
    if sec < 120:
        return "The user reloaded the page just moments ago."
    if sec < 3600:
        return f"The user was last here about {sec // 60} minutes ago."
    if sec < 86400:
        return f"The user was last here about {sec // 3600} hours ago."
    return f"The user was last here about {sec // 86400} days ago."


def vibe(tz_name: str = "", away: int | None = None, now: datetime | None = None) -> dict:
    try:
        tz = ZoneInfo(tz_name)         # client input: anything invalid falls back
    except Exception:
        tz = ZoneInfo(DEFAULT_TZ)
    now = now.astimezone(tz) if now else datetime.now(tz)
    _, label, mood, desc = _period(now.hour)
    hol = holiday_name(now.date()) if tz.key in MY_TZ else None
    wd = now.weekday()                 # Monday = 0
    if hol:
        mood, desc = "warm", f"festive and in a good mood because it is {hol}"
    elif wd == 0 and now.hour < 12:
        mood, desc = "annoyed", "dreading Monday and not hiding it"
    elif wd == 4 and now.hour >= 15:
        mood, desc = "amused", "in full Friday-evening mode"
    elif wd >= 5:
        desc += "; it is the weekend, so extra lazy"

    prompt = (f"\n\n# RIGHT NOW\nIt is {now:%A, %d %B %Y, %H:%M} ({tz.key}), {label}.\n"
              f"Your baseline mood right now: {desc}.\n"
              "Let this colour your wording and energy subtly. Do not recite the time or "
              "your mood unless it comes up naturally. The user's current messages "
              "always take priority over this baseline.\n")
    if hol:
        prompt += f"Today is {hol} in Malaysia.\n"
    if away is not None:
        prompt += away_text(away) + " Only react to this if it feels natural.\n"
    return {"mood": mood, "label": f"{mood} · {now:%A} {label}", "prompt": prompt}


# ---------------------------------------------------------------- models
class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)
    sig: str = Field(default="", max_length=64)


class Chat(BaseModel):
    tz: str = Field(default="", max_length=64)
    away: int | None = Field(default=None, ge=0, le=315_360_000)   # seconds since last visit
    messages: list[Msg] = Field(min_length=1, max_length=20)


if (BASE / "static").is_dir():
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

ICON = next((p for p in (BASE / "echoid.png", BASE / "echoid.jpeg") if p.exists()), None)


# ---------------------------------------------------------------- routes
@app.get("/")
def home():
    return FileResponse(BASE / "index.html")


@app.get("/echoid.png")
def icon():
    if ICON is None:
        raise HTTPException(404, "Not found.")
    return FileResponse(ICON, headers={"Cache-Control": "public, max-age=86400"})


@app.get("/vibe")
def get_vibe(tz: str = Query(default="", max_length=64)):
    v = vibe(tz)                 # how ECHOID feels right now; no AI call, cheap
    return {"mood": v["mood"], "label": v["label"]}


@app.get("/health")
def health():
    return {"status": "ok"}      # for Render health checks / uptime pingers


@app.post("/chat")
def chat(c: Chat, request: Request):
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        log.error("GROQ_API_KEY is missing")
        raise HTTPException(503, "AI service is not configured.")

    check_limits(client_ip(request))

    history = []
    for m in c.messages:
        if m.role == "user":
            if len(m.content) > 1000:
                raise HTTPException(422, "Message too long.")
            history.append({"role": "user", "content": m.content})
        elif hmac.compare_digest(m.sig, sign(m.content)):
            history.append({"role": "assistant", "content": m.content})
        # unsigned/forged assistant messages are silently dropped

    if not history or history[-1]["role"] != "user":
        raise HTTPException(422, "Last message must come from the user.")

    vb = vibe(c.tz, c.away)

    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": MODEL,
                "messages": [{"role": "system", "content": SYSTEM + vb["prompt"]}] + history,
                "max_completion_tokens": 1024,
                "stream": False,
            },
            timeout=30,
        )
        log.info("Groq status %s", r.status_code)
        if r.status_code == 429:
            raise HTTPException(429, "AI usage limit reached.")
        r.raise_for_status()
        reply = (r.json()["choices"][0]["message"].get("content") or "").strip()
    except HTTPException:
        raise
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        log.warning("Groq request failed: %s", type(e).__name__)
        raise HTTPException(502, "AI service temporarily unavailable.")

    if not reply:
        raise HTTPException(502, "ECHOID had nothing to say. Try again.")

    mood = detect_mood(reply)
    if mood == "idle":           # no emoticon used: fall back to the time-based mood
        mood = vb["mood"]
    return {"reply": reply, "sig": sign(reply), "mood": mood}
