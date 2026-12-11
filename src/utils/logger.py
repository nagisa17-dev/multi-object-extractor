# 파일 + 콘솔 듀얼 핸들러 로거 설정 모듈.
import logging
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from src.utils.config import LOGS_DIR, ensure_dir

_LOCK = threading.Lock()
_INITIALIZED = False
_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def _resolve_log_dir() -> Path:
    """Try LOGS_DIR; if not writable (e.g. read-only USB), fall back to system temp."""
    try:
        return ensure_dir(LOGS_DIR)
    except Exception as e:
        fallback = Path(tempfile.gettempdir()) / "multi_object_extractor_logs"
        try:
            fallback.mkdir(parents=True, exist_ok=True)
        except Exception:
            return Path(tempfile.gettempdir())
        sys.stderr.write(
            f"[warn] cannot write to {LOGS_DIR} ({e}); using {fallback}\n"
        )
        return fallback


def setup_logger(level: int = logging.INFO) -> None:
    """Initialize root logger with file + console handlers. Idempotent."""
    global _INITIALIZED
    with _LOCK:
        if _INITIALIZED:
            return

        log_dir = _resolve_log_dir()
        log_path = log_dir / f"app_{datetime.now().strftime('%Y%m%d')}.log"

        root = logging.getLogger()
        root.setLevel(level)

        formatter = logging.Formatter(_LOG_FORMAT)

        # remove pre-existing handlers attached by other libs to avoid dup output
        for h in list(root.handlers):
            root.removeHandler(h)

        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        root.addHandler(console_handler)

        _INITIALIZED = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger. Caller may invoke setup_logger() first; if not, returns logger anyway."""
    return logging.getLogger(name)
