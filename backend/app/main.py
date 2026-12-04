"""Vanthal Health API. Also serves the built React app from ../frontend/dist when present."""
import logging
from contextlib import asynccontextmanager
import os
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import auth
from . import models as m
from .auth import create_token, current_user, verify_password
from .db import IS_SQLITE, SessionLocal, get_db
from .routers import analytics, operations, resources
from .seed import ensure_admin, generate, is_empty

log = logging.getLogger("vanthal")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    startup()
    yield


app = FastAPI(title="Vanthal Health API", version="1.0.0", lifespan=lifespan)

origins = [o for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])


def _load_secret_key(db: Session) -> None:
    """Without SECRET_KEY, create one signing key and keep it in the database,
    so logins survive restarts (free hosting restarts often)."""
    if os.getenv("SECRET_KEY"):
        return
    row = db.get(m.AppSetting, "secret_key")
    if row is None:
        row = m.AppSetting(key="secret_key", value=secrets.token_urlsafe(48))
        db.add(row)
        db.commit()
    auth.SECRET_KEY = row.value


def startup() -> None:
    with SessionLocal() as db:
        if is_empty():
            log.warning("Empty database: generating synthetic data")
            print(generate(db))
        password = os.getenv("ADMIN_PASSWORD")
        if not password:
            if not IS_SQLITE:
                raise RuntimeError("Set ADMIN_PASSWORD before running against a real database")
            password = "admin123"   # local development only
        ensure_admin(db, os.getenv("ADMIN_USERNAME", "admin"), password)
        _load_secret_key(db)


class Login(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(m.User).where(m.User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return {"token": create_token(user.username, user.role),
            "user": {"username": user.username, "full_name": user.full_name, "role": user.role}}


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return {"username": user.username, "full_name": user.full_name, "role": user.role}


@app.get("/api/health")
def health():
    return {"ok": True}


for r in resources.routers:
    app.include_router(r)
app.include_router(operations.router)
app.include_router(analytics.router)

# ---- single-page app
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
