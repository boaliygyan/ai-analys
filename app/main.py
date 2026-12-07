from __future__ import annotations
import logging, os
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import db
from .classifier import CATEGORIES, analyze

APP_VERSION = "1.0.0"
SERVICE_NAME = os.getenv("SERVICE_NAME", "api")
STATIC_DIR = Path(__file__).parent / "static"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.info("Старт сервиса %s, версия %s", SERVICE_NAME, APP_VERSION)
    db.wait_for_db()
    db.init_db()
    log.info("Категорий в классификаторе: %s", len(CATEGORIES) - 1)
    yield
    log.info("Остановка сервиса %s", SERVICE_NAME)


app = FastAPI(title="AI Feedback Analyzer", version=APP_VERSION, lifespan=lifespan)


class FeedbackIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health():
    payload = {"status": "ok", "service": SERVICE_NAME, "version": APP_VERSION}
    try:
        payload["db"] = db.db_info()
    except psycopg.Error as exc:
        payload.update(status="degraded", db=str(exc))
        return JSONResponse(payload, status_code=503)
    return payload


@app.post("/api/analyze")
def analyze_only(item: FeedbackIn):
    return {"version": APP_VERSION, "stored": False, "text": item.text, "result": analyze(item.text)}


@app.post("/api/feedback", status_code=201)
def create_feedback(item: FeedbackIn):
    result = analyze(item.text)
    try:
        saved = db.save_feedback(item.text, result)
    except psycopg.Error as exc:
        log.error("Ошибка записи в БД: %s", exc)
        raise HTTPException(status_code=503, detail="База данных недоступна") from exc
    log.info("Обращение id=%s -> %s (%s)", saved["id"], result["category"], result["priority"])
    return {"version": APP_VERSION, "stored": True, "id": saved["id"],
            "created_at": saved["created_at"].isoformat(), "text": item.text, "result": result}


@app.get("/api/feedback")
def get_feedback(limit: int = Query(20, ge=1, le=100)):
    try:
        return {"version": APP_VERSION, "items": db.list_feedback(limit)}
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/stats")
def get_stats():
    try:
        return {"version": APP_VERSION, **db.stats()}
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/db-check")
def db_check():
    try:
        return db.db_info()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

