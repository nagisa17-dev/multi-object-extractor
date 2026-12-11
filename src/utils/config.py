# 프로젝트 경로 및 리소스 경로 헬퍼.
import sys
from pathlib import Path

# Source-tree root in dev. In a frozen PyInstaller EXE this resolves into the
# _MEIPASS extraction dir (since __file__ lives there) and should ONLY be used as
# a fallback by get_resource_path -- never for writable paths.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

if getattr(sys, "frozen", False):
    # PyInstaller onefile: write logs/output next to the EXE, not into _MEIPASS temp.
    RUNTIME_ROOT = Path(sys.executable).resolve().parent
else:
    RUNTIME_ROOT = PROJECT_ROOT

LOGS_DIR = RUNTIME_ROOT / "logs"
OUTPUT_DIR = RUNTIME_ROOT / "output"
DEFAULT_OUTPUT_DIR = OUTPUT_DIR  # user can override at runtime
SETTINGS_PATH = RUNTIME_ROOT / "config.json"  # 사용자 설정 영속화


def get_resource_path(rel: str) -> Path:
    """Resolve a read-only resource path. Works in both dev and PyInstaller-frozen."""
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / rel
    return PROJECT_ROOT / rel


def ensure_dir(path: Path) -> Path:
    """Create directory if missing, return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
