import os
from fastapi import HTTPException
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import requests

app = FastAPI()
BASE = Path(__file__).parent

SYSTEM = 'You are an AI assistant under your creator VICTOR. Answer briefly with abit ragebait and humor. If unsure, just say go back ask ur mother'

class Msg(BaseModel):
    role: str
    content: str = Field(max_length=1000)

class Chat(BaseModel):
    messages: list[Msg] = Field(max_length=20)

@app.get('/')
def home():
    return FileResponse(BASE / 'index.html')

@app.get('/echoid.png')
def icon():
    return FileResponse(BASE / 'echoid.jpeg')

@app.post('/chat')
def chat(c: Chat):

    msgs = [{
        'role': 'system',
        'content': SYSTEM
    }]

    msgs += [
        m.model_dump()
        for m in c.messages
        if m.role in ('user', 'assistant')
    ]

    api_key = os.environ.get("GROQ_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured."
        )

    try:
        r = requests.post(
            'https://api.groq.com/openai/v1/chat/completions',

            headers={
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json'
            },

            json={
                'model': 'openai/gpt-oss-20b',
                'messages': msgs,
                'max_completion_tokens': 1024,
                'stream': False
            },

            timeout=60
        )

        if r.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="AI usage limit reached."
            )

        print("Groq API status:", r.status_code, flush=True)
        r.raise_for_status()

        return {
            'reply': r.json()['choices'][0]['message']['content']
        }

    except requests.RequestException as e:
        print("Groq request failed:", type(e).__name__, flush=True)

    raise HTTPException(
        status_code=502,
        detail="AI service temporarily unavailable."
    )