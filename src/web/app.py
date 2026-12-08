# -*- coding: utf-8 -*-
"""
Module: VQuant XAU/USD Web Management Portal (FastAPI + SQLite Auth + Multi-MT5)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)
"""

import os
import sys
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.config import settings
from src.web.deps import get_optional_user
from src.web.routes.ai import router as ai_router
from src.web.routes.auth import router as auth_router
from src.web.routes.backtest import router as backtest_router
from src.web.routes.mt5 import router as mt5_router
from src.web.routes.settings import router as settings_router
from src.web.routes.telemetry import router as telemetry_router
from src.web.routes.trading import router as trading_router
from src.web.state import portal_state

WEB_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(WEB_DIR, "static")
TEMPLATE_INDEX = os.path.join(WEB_DIR, "templates", "index.html")
TEMPLATE_LOGIN = os.path.join(WEB_DIR, "templates", "login.html")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    portal_state.startup()
    try:
        yield
    finally:
        portal_state.shutdown()


app = FastAPI(
    title="VQuant XAU/USD AI Trading Portal",
    description="Spot Gold (XAU/USD) Quantitative Desk — SQLite Config, Portal Auth, Multi-MT5 Gateways & Realistic Backtest Lab",
    version="6.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(auth_router)
app.include_router(telemetry_router)
app.include_router(trading_router)
app.include_router(mt5_router)
app.include_router(backtest_router)
app.include_router(ai_router)
app.include_router(settings_router)


@app.get("/login", response_class=HTMLResponse)
def login_page(user: Optional[Dict[str, Any]] = Depends(get_optional_user)):
    if user:
        return RedirectResponse(url="/", status_code=302)
    with open(TEMPLATE_LOGIN, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/", response_class=HTMLResponse)
def index_page(user: Optional[Dict[str, Any]] = Depends(get_optional_user)):
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    with open(TEMPLATE_INDEX, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.web.app:app", host=settings.web_host, port=settings.web_port, reload=False)
