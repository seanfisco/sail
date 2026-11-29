"""SAIL entry point: uvicorn sail.main:app --host 127.0.0.1 --port 8002"""
from __future__ import annotations

from .api.routes import app, create_app

__all__ = ["app", "create_app"]
