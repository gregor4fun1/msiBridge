"""Runtime path + logging helpers that differ between a source checkout and a
PyInstaller frozen build (sys.frozen / sys._MEIPASS)."""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FMT = "%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s"


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def web_dir() -> Path:
    """The bundled web/ directory: _MEIPASS/web when frozen, else <repo>/web."""
    if _frozen():
        return Path(sys._MEIPASS) / "web"          # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent / "web"


def log_dir() -> Path:
    return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "MSI Bridge" / "logs"


def configure_logging(level: str) -> None:
    """File logging into %ProgramData%\\MSI Bridge\\logs when frozen (no console),
    else the usual stderr basicConfig. Idempotent."""
    if _frozen():
        d = log_dir()
        d.mkdir(parents=True, exist_ok=True)
        root = logging.getLogger()
        root.setLevel(level)
        if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
            handler = RotatingFileHandler(
                d / "msi-bridge.log", maxBytes=1_000_000, backupCount=3,
                encoding="utf-8")
            handler.setFormatter(logging.Formatter(_FMT))
            root.addHandler(handler)
    else:
        logging.basicConfig(level=level, format=_FMT)
    logging.getLogger("asyncio").setLevel(logging.INFO)
    logging.getLogger("multipart").setLevel(logging.INFO)
