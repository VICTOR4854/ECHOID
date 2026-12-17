"""Limit request bytes before JSON parsing and record only operational counters."""
import asyncio
import json
import logging
from time import perf_counter
from starlette.responses import JSONResponse
from .limits import Window

log = logging.getLogger("echoid")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler())
log.propagate = False
MAX_BYTES = 131072

class Guard:
    def __init__(self, app, per_minute):
        self.app = app
        self.window = Window(per_minute, 60)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope,receive,send)
        chat = scope["method"] == "POST" and scope["path"].rstrip("/") == "/chat"
        start = perf_counter()
        metrics = {"route":"guard", "status":500, "groq_calls":0}
        scope.setdefault("state",{})["metrics"] = metrics
        started = False

        async def output(msg):
            nonlocal started
            if msg["type"]=="http.response.start":
                started = True
                metrics["status"] = msg["status"]
                headers = msg.setdefault("headers",[])
                headers.extend([(b'x-content-type-options',b'nosniff'),
                                (b'x-frame-options',b'DENY'),
                                (b'referrer-policy',b'no-referrer')])
                if chat:
                    headers.append((b'cache-control',b'no-store'))

                    if "social" in metrics:
                        headers.append((
                            b'x-social-tokens',
                            metrics["social"].encode("ascii")
                        ))
            await send(msg)

        async def reject(code, detail, headers=None):
            await JSONResponse({"detail":detail},status_code=code,headers=headers)(scope,receive,output)

        try:
            if not chat:
                return await self.app(scope,receive,output)
            peer = (scope.get("client") or ("unknown",0))[0]
            retry = self.window.check(peer)
            if retry:
                return await reject(429,"Too many messages. Please slow down.",{"Retry-After":str(retry)})
            body = bytearray()
            try:
                async with asyncio.timeout(12):
                    while True:
                        event = await receive()
                        if event["type"]=="http.disconnect":
                            metrics["status"]=499
                            return
                        block=event.get("body",b"")
                        if len(body)+len(block)>MAX_BYTES:
                            return await reject(413,"Message history is too large.")
                        body.extend(block)
                        if not event.get("more_body"):
                            break
            except TimeoutError:
                return await reject(408,"Request timed out.")
            content_type=dict(scope["headers"]).get(b"content-type",b"").split(b";")[0].strip().lower()
            if content_type!=b"application/json":
                return await reject(415,"Send JSON only.")
            sent=False
            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent=True
                return {"type":"http.request","body":bytes(body),"more_body":False}
            await self.app(scope,replay,output)
        except Exception:
            if started or not chat:
                raise
            await reject(500,"Unexpected chat error. Please try again.")
        finally:
            if chat:
                metrics["latency_ms"]=round((perf_counter()-start)*1000)
                log.info(json.dumps(metrics,separators=(",",":")))
