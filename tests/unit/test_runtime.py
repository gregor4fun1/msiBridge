import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from msi_bridge import runtime


def test_web_dir_source_mode(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    # src/msi_bridge/runtime.py -> repo root -> /web
    expected = Path(runtime.__file__).resolve().parent.parent.parent / "web"
    assert runtime.web_dir() == expected


def test_web_dir_frozen_uses_meipass(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert runtime.web_dir() == tmp_path / "web"


def test_log_dir_uses_programdata(monkeypatch, tmp_path):
    monkeypatch.setenv("ProgramData", str(tmp_path))
    assert runtime.log_dir() == tmp_path / "MSI Bridge" / "logs"


def test_configure_logging_frozen_attaches_file_handler(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("ProgramData", str(tmp_path))
    root = logging.getLogger()
    saved = root.handlers[:]
    try:
        root.handlers = []
        runtime.configure_logging("INFO")
        fh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(fh) == 1
        assert Path(fh[0].baseFilename) == tmp_path / "MSI Bridge" / "logs" / "msi-bridge.log"
        # idempotent: a second call does not stack another file handler
        runtime.configure_logging("INFO")
        assert len([h for h in root.handlers if isinstance(h, RotatingFileHandler)]) == 1
    finally:
        for h in root.handlers:
            if isinstance(h, RotatingFileHandler):
                h.close()
        root.handlers = saved


def test_configure_logging_source_mode_no_file_handler(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setenv("ProgramData", str(tmp_path))
    root = logging.getLogger()
    saved = root.handlers[:]
    try:
        root.handlers = []
        runtime.configure_logging("INFO")
        assert not any(isinstance(h, RotatingFileHandler) for h in root.handlers)
    finally:
        root.handlers = saved
