"""One provider call per AI turn. Never log keys, prompts, replies or upstream bodies."""
import asyncio
import httpx
from fastapi import HTTPException

URL = "https://api.groq.com/openai/v1/chat/completions"

async def complete(cfg, messages, metrics, transport=None, *, model, casual):
    if not cfg.key:
        raise HTTPException(503, "AI chat is not configured.")
    payload = {
        "model": model,
        "messages": messages,
        "max_completion_tokens": 512 if casual else 1024,
        "stream": False
    }

    if casual and model in {
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b"
    }:
        payload["reasoning_effort"] = "low"

    metrics["mode"] = "casual" if casual else "standard"
    metrics["groq_calls"] = 1
    try:
        async with asyncio.timeout(45):
            async with httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(40, connect=5)) as client:
                r = await client.post(URL, headers={"Authorization":"Bearer " + cfg.key},
                    json=payload)
    except (TimeoutError, httpx.TimeoutException):
        raise HTTPException(504, "AI took too long. Please try again.") from None
    except httpx.HTTPError:
        raise HTTPException(502, "Cannot connect to the AI service.") from None

    metrics["provider_status"] = r.status_code

    left = r.headers.get("x-ratelimit-remaining-tokens", "")
    cap = r.headers.get("x-ratelimit-limit-tokens", "")

    if all(v.isascii() and v.isdigit() and len(v) <= 12 for v in (left,cap)):
        if 0 <= int(left) <= int(cap) and int(cap) > 0:
            metrics["social"] = left + "/" + cap
    for suffix, key in [
        ("requests", "rpd_left"),
        ("tokens", "tpm_left")
    ]:
        value = r.headers.get(
            "x-ratelimit-remaining-" + suffix, ""
        )

        if value.isascii() and value.isdigit() and len(value) <= 12:
            metrics[key] = int(value)

    if r.status_code == 429:
        delay = r.headers.get("retry-after", "")
        headers = {"Retry-After":delay} if delay.isascii() and delay.isdigit() and len(delay)<=6 and int(delay)>0 else {"Retry-After":"30"}
        raise HTTPException(429, "AI provider limit reached. Try again later.", headers=headers)
    if r.status_code in (401,403):
        raise HTTPException(503, "AI authorization failed. Contact the site owner.")
    if not r.is_success:
        raise HTTPException(502, "AI service could not complete the request.")
    try:
        data = r.json()
        reply = data["choices"][0]["message"]["content"]
        if not isinstance(reply,str) or not reply.strip():
            raise ValueError
    except (KeyError, IndexError, TypeError, ValueError):
        raise HTTPException(502, "AI returned no usable reply. Please try again.") from None
    usage = data.get("usage")
    if isinstance(usage,dict):
        for k in ("prompt_tokens","completion_tokens"):
            if type(usage.get(k)) is int:
                metrics[k] = usage[k]
    return reply
