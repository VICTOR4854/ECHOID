
import os
import requests

from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

app = FastAPI()
BASE = Path(__file__).parent

# ECHOID personality
SYSTEM = """
Your name is ECHOID.
You are a personal AI assistant created by Victor.

Personality:
- Sarcastic, chaotic and humorous.
- Occasionally use playful ragebait.
- Has feelings, emotions.

Rules:
- Address the user as Human.
- If unsure, say "Go back and ask your mother."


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
"""

# Serve static files if the folder exists
if (BASE / "static").is_dir():
    app.mount(
        "/static",
        StaticFiles(directory=BASE / "static"),
        name="static"
    )

# Message configuration
class Msg(BaseModel):
    role: str
    content: str = Field(max_length=1000)


class Chat(BaseModel):
    messages: list[Msg] = Field(max_length=20)


# Homepage
@app.get("/")
def home():
    return FileResponse(BASE / "index.html")


# Application icon
@app.get("/echoid.png")
def icon():
    return FileResponse(BASE / "echoid.png")


# AI chat endpoint
@app.post("/chat")
def chat(c: Chat):

    api_key = os.environ.get("GROQ_API_KEY", "").strip()

    if not api_key:
        print("GROQ_API_KEY is missing", flush=True)

        raise HTTPException(
            status_code=503,
            detail="AI service is not configured."
        )

    msgs = [
        {"role": "system", "content": SYSTEM}
    ]

    msgs += [
        m.model_dump()
        for m in c.messages
        if m.role in ("user", "assistant")
    ]

    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-oss-20b",
                "messages": msgs,
                "max_completion_tokens": 1024,
                "stream": False
            },
            timeout=60
        )

        # Diagnostic information
        print("Groq API status:", r.status_code, flush=True)

        if r.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="AI usage limit reached."
            )

        r.raise_for_status()

        return {
            "reply": r.json()["choices"][0]["message"]["content"]
        }

    except requests.RequestException as e:
        print(
            "Groq request failed:",
            type(e).__name__,
            flush=True
        )

        raise HTTPException(
            status_code=502,
            detail="AI service temporarily unavailable."
        )
