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
