"""Run with: python -m uvicorn main:app --port 8000"""
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.config import BASE, Settings
from app.routes import routes
from app.security import Guard

def create_app(cfg=None, transport=None):
    cfg = cfg or Settings.from_env()
    api = FastAPI(title="ECHOID", version="4.0", docs_url=None, redoc_url=None, openapi_url=None)
    api.add_middleware(Guard, per_minute=cfg.per_minute)

    @api.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail":"Invalid chat request. Check your message and try again."},
                            status_code=422)

    api.include_router(routes(cfg, transport))
    if (BASE/"static").is_dir():
        api.mount("/static",StaticFiles(directory=BASE/"static"),name="static")
    return api

app = create_app()

# Pocket 1.0
from pathlib import Path as _PocketPath
from fastapi.responses import FileResponse as _PocketFile
_pocket_dir = _PocketPath(__file__).resolve().parent / "pocket"

@app.get("/pocket-sw.js", include_in_schema=False)
def pocket_worker():
    return _PocketFile(_pocket_dir/"worker.js",media_type="application/javascript",headers={"Cache-Control":"no-cache"})

@app.get("/pocket/{item}", include_in_schema=False)
def pocket_asset(item:str):
    from fastapi import HTTPException
    types={"icon180.png":"image/png","icon192.png":"image/png","icon512.png":"image/png","offline.html":"text/html","app.webmanifest":"application/manifest+json"}
    if item not in types:
        raise HTTPException(404)
    return _PocketFile(_pocket_dir/item,media_type=types[item],headers={"Cache-Control":"no-cache"})
