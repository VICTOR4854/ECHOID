"""One provider call per AI turn. Never log keys, prompts, replies or upstream bodies."""
import asyncio
import httpx
from fastapi import HTTPException

URL = "https://api.groq.com/openai/v1/chat/completions"

async def complete(cfg, messages, metrics, transport=None, *, model, casual, tools=False):
    if not cfg.key:
        raise HTTPException(503, "AI chat is not configured.")
    payload = {
        "model": model,
        "messages": messages,
        "max_completion_tokens": 512 if casual else 1024,
        "stream": False
    }

    level = metrics["level"]

    if model in {
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b"
    }:

        payload["reasoning_effort"] = level

        payload["max_completion_tokens"] = {

            "low":512,
            "medium":1024,
            "high":2048

        }[level]

    metrics["effort"] = payload.get(
        "reasoning_effort",
        "default"
    )

    metrics["mode"] = "casual" if casual else "standard"
    if tools:
        payload["tools"] = TOOLS

    metrics["groq_calls"] += 1
    metrics.pop("provider_status",None)
    metrics.pop("social",None)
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
        msg = data["choices"][0]["message"]

        if not isinstance(msg,dict):
            raise ValueError

        reply = msg.get("content")
        if not msg.get("tool_calls") and (not isinstance(reply,str) or not reply.strip()):
            raise ValueError
    except (KeyError, IndexError, TypeError, ValueError):
        raise HTTPException(502, "AI returned no usable reply. Please try again.") from None
    usage = data.get("usage")
    if isinstance(usage,dict):
        for k in ("prompt_tokens","completion_tokens"):
            if type(usage.get(k)) is int:
                metrics[k] = metrics.get(k,0) + usage[k]
    metrics["incomplete"] = (
        bool(msg.get("tool_calls"))
        or data["choices"][0].get("finish_reason") == "length"
    )

    return msg


# ==========================================
# ECHOID 4.3 — TOOL ENGINE
# ==========================================

import ast
import json
import operator
import re

from decimal import Decimal


# Allowed mathematical operators

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow
}

ERROR = (
    "I cannot calculate that. "
    "Check the numbers, operators and limits."
)


# ==========================================
# TOOL 1 — SAFE CALCULATOR
# ==========================================

def calculate(s):

    try:

        if not isinstance(s,str) or len(s)>120:
            return ERROR

        s = (
            s.strip()
            .replace("×","*")
            .replace("÷","/")
        )


        # Convert percentage questions

        pct = re.fullmatch(
            r"([0-9]+(?:\.[0-9]+)?)\s*%\s+of\s+([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(\.[0-9]+)?",
            s,
            re.I
        )

        if pct:

            s = (
                pct[1]
                + "*"
                + pct[2].replace(",","")
                + (pct[3] or "")
                + "/100"
            )


        # Reject unsupported characters

        if not re.fullmatch(
            r"[0-9. +*/%()-]+",
            s
        ):
            return ERROR


        # Parse expression without eval()

        root = ast.parse(s,mode="eval")

        if len(list(ast.walk(root))) > 48:
            return ERROR


        def read(node):

            if (
                isinstance(node,ast.Constant)
                and type(node.value) in (int,float)
            ):

                return Decimal(
                    ast.get_source_segment(s,node)
                )


            if (
                isinstance(node,ast.UnaryOp)
                and type(node.op) in (ast.UAdd,ast.USub)
            ):

                return read(node.operand) * (
                    -1 if isinstance(node.op,ast.USub)
                    else 1
                )


            if (
                not isinstance(node,ast.BinOp)
                or type(node.op) not in OPS
            ):
                raise ValueError


            a = read(node.left)
            b = read(node.right)


            # Prevent excessive exponentiation

            if isinstance(node.op,ast.Pow):

                if abs(b)>100 or b!=b.to_integral_value():
                    raise ValueError


            value = OPS[type(node.op)](a,b)

            if (
                not value.is_finite()
                or abs(value.adjusted())>200
            ):
                raise ValueError

            return value


        return format(
            read(root.body).normalize(),
            "f"
        )


    except (
        ArithmeticError,
        SyntaxError,
        TypeError,
        ValueError,
        RecursionError
    ):

        return ERROR


# ==========================================
# DIRECT CALCULATION — ZERO GROQ CALLS
# ==========================================

def direct_math(text):

    s = text.strip().rstrip("?？").strip()

    if s.lower().startswith("calc:"):
        return calculate(s[5:])

    s = re.sub(
        r"^(?:what is|calculate|berapa)\s+",
        "",
        s,
        flags=re.I
    )


    # Avoid interpreting dates as arithmetic

    if re.fullmatch(
        r"[0-9]{1,4}[-/][0-9]{1,2}[-/][0-9]{1,4}",
        s
    ):
        return None


    # Percentage expressions

    if re.fullmatch(
        r"[0-9. ]+%\s+of\s+[0-9., ]+",
        s,
        re.I
    ):
        return calculate(s)


    # Normal mathematical expressions

    if (
        re.fullmatch(r"[0-9. +*/%()×÷-]+",s)
        and re.search(r"[0-9)]\s*[+*/%×÷-]",s)
    ):

        return calculate(s)

    return None


# ==========================================
# TOOL DEFINITIONS
# ==========================================

def spec(name,desc,props):

    return {
        "type":"function",

        "function":{

            "name":name,
            "description":desc,

            "parameters":{
                "type":"object",
                "properties":props,
                "required":list(props),
                "additionalProperties":False
            }
        }
    }


TOOLS = [

    spec(
        "calculator",

        "Compute arithmetic using + - * / ** % "
        "(remainder). Use 0.175*2340 for "
        "17.5% of 2340.",

        {
            "expression":{
                "type":"string",
                "maxLength":120
            }
        }
    ),

    spec(
        "current_time",
        "Read the visitor's local date and time.",
        {}
    )

]


# ==========================================
# VALIDATED TOOL EXECUTION
# ==========================================

def run(name,args,ctx):

    try:

        d = json.loads(args)


        if (
            name=="calculator"
            and isinstance(d,dict)
            and set(d)=={"expression"}
        ):

            return calculate(d["expression"])


        if name=="current_time" and d=={}:

            return (
                f"{ctx['day']} "
                f"{ctx['date']} "
                f"{ctx['clock']} "
                f"({ctx['tz']})"
            )


    except (ValueError,RecursionError):
        pass

    return ERROR


# ==========================================
# ECHOID THINKING ENGINE
# ==========================================

async def think(
    cfg,
    messages,
    metrics,
    transport,
    *,
    daily,
    ctx,
    question,
    **options
):

    # Only offer tools for relevant questions

    use = (
        not options.get("casual")
        and re.search(
            r"[0-9%]|calculate|math|time|date|clock|pukul|kira|berapa|时间|几点|计算",
            question,
            re.I
        )
    )


    try:

        async with asyncio.timeout(55):

            # Maximum three tool executions
            # followed by one final AI response

            for step in range(4 - metrics["groq_calls"]):


                # Count additional AI requests
                # against the existing daily budget

                if step:

                    retry = daily.check("shared")

                    if retry:

                        raise HTTPException(
                            429,
                            "Daily AI budget reached.",
                            headers={
                                "Retry-After":str(retry)
                            }
                        )


                enabled = bool(use and metrics["groq_calls"] < 3)


                # Request AI reasoning

                msg = await complete(
                    cfg,
                    messages,
                    metrics,
                    transport,
                    tools=enabled,
                    **options
                )

                calls = msg.get("tool_calls")


                # No tool required

                if not calls:
                    return msg["content"]


                # Reject unexpected tool requests

                if (
                    not enabled
                    or not isinstance(calls,list)
                    or len(calls)!=1
                ):

                    return "I cannot run that tool request."


                call = calls[0]

                if (
                    not isinstance(call,dict)
                    or call.get("type")!="function"
                    or not isinstance(call.get("function"),dict)
                ):

                    return ERROR


                f = call["function"]

                name = f.get("name")
                args = f.get("arguments")
                cid = call.get("id")


                if (
                    name not in ("calculator","current_time")
                    or not isinstance(cid,str)
                    or not re.fullmatch(
                        r"[a-zA-Z0-9_-]{1,128}",
                        cid
                    )
                    or not isinstance(args,str)
                    or len(args)>512
                    or re.search(r"[\ud800-\udfff]",args)
                ):

                    return "I cannot run that tool request."


                # Execute validated function

                async with asyncio.timeout(3):

                    result = await asyncio.to_thread(
                        run,
                        name,
                        args,
                        ctx
                    )


                metrics["tool_calls"] = step+1


                safe = {
                    "id":cid,
                    "type":"function",
                    "function":{
                        "name":name,
                        "arguments":args
                    }
                }


                # Return tool result to Groq

                messages.extend([

                    {
                        "role":"assistant",
                        "content":None,
                        "tool_calls":[safe]
                    },

                    {
                        "role":"tool",
                        "tool_call_id":cid,
                        "content":result[:2000]
                    }

                ])


    except TimeoutError:

        raise HTTPException(
            504,
            "Calculation timed out."
        ) from None

