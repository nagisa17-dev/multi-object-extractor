# 사용자 설정값을 config.json 에 저장/로드하는 모듈.
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from src.constants import (
    BG_COLOR,
    CANVAS_H_DEFAULT,
    CANVAS_SIZE_MAX,
    CANVAS_SIZE_MIN,
    CANVAS_W_DEFAULT,
    CLOSE_KERNEL_MAX,
    CLOSE_KERNEL_MIN,
    FILL_RATIO,
    FILL_RATIO_MAX,
    FILL_RATIO_MIN,
    MORPH_CLOSE_KERNEL,
    SPLIT_KERNEL,
    SPLIT_KERNEL_MAX,
    SPLIT_KERNEL_MIN,
    USE_SUBFOLDER_DEFAULT,
)
from src.i18n import DEFAULT_LANGUAGE, LANGUAGES
from src.utils.color import parse_hex, to_hex
from src.utils.config import SETTINGS_PATH
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class UserSettings:
    """사용자가 헤더 우측 설정 바에서 조절 가능한 값 + 최근 사용한 저장 폴더. config.json 으로 영속화.

    v3.2 에서 canvas_size 단일값 → canvas_w / canvas_h 분리 (직사각형 허용).
    이전 버전 config.json (canvas_size 만 있음) 도 load_settings 에서 호환 처리.
    """

    canvas_w: int = CANVAS_W_DEFAULT
    canvas_h: int = CANVAS_H_DEFAULT
    fill_ratio: float = FILL_RATIO
    close_kernel: int = MORPH_CLOSE_KERNEL
    split_kernel: int = SPLIT_KERNEL  # v3.5: 가는 연결부 분리 폭 (0 = 끔)
    last_output_dir: str = ""  # 빈 문자열 = 미설정 → DEFAULT_OUTPUT_DIR 사용
    use_subfolder: bool = USE_SUBFOLDER_DEFAULT  # v3.4: 원본이름 하위 폴더에 저장
    language: str = DEFAULT_LANGUAGE  # v3.7: 화면 언어 (ko / en)
    source_bg: str = to_hex(BG_COLOR)  # v3.8: 원본에서 배경으로 볼 색 (#RRGGBB)
    output_bg: str = to_hex(BG_COLOR)  # v3.8: 결과 이미지 배경색 (#RRGGBB)
    keep_background: bool = False  # v3.9: 배경 교체 끄기 (원본 배경/그림자 유지)

    def clamp(self) -> "UserSettings":
        """범위를 벗어난 값을 안전한 범위로 보정."""
        cw = int(self.canvas_w)
        self.canvas_w = max(CANVAS_SIZE_MIN, min(CANVAS_SIZE_MAX, cw))

        ch = int(self.canvas_h)
        self.canvas_h = max(CANVAS_SIZE_MIN, min(CANVAS_SIZE_MAX, ch))

        fr = float(self.fill_ratio)
        self.fill_ratio = max(FILL_RATIO_MIN, min(FILL_RATIO_MAX, fr))

        ck = int(self.close_kernel)
        self.close_kernel = max(CLOSE_KERNEL_MIN, min(CLOSE_KERNEL_MAX, ck))

        sk = int(self.split_kernel)
        self.split_kernel = max(SPLIT_KERNEL_MIN, min(SPLIT_KERNEL_MAX, sk))

        # last_output_dir 은 경로 문자열. 존재 여부는 사용 시점에 ensure_dir 가 처리.
        # None / non-str 은 빈 문자열로 정규화.
        if not isinstance(self.last_output_dir, str):
            self.last_output_dir = ""
        # JSON 이 bool 이 아닌 값을 주면 기본값으로.
        if not isinstance(self.use_subfolder, bool):
            self.use_subfolder = USE_SUBFOLDER_DEFAULT
        if self.language not in LANGUAGES:
            self.language = DEFAULT_LANGUAGE
        self.source_bg = _normalize_color(self.source_bg)
        self.output_bg = _normalize_color(self.output_bg)
        if not isinstance(self.keep_background, bool):
            self.keep_background = False
        return self


def _normalize_color(value: Any) -> str:
    """색상 코드를 #RRGGBB 로 통일. 잘못된 값은 흰색."""
    try:
        return to_hex(parse_hex(str(value)))
    except ValueError:
        logger.warning(f"invalid color in settings {value!r}; using default")
        return to_hex(BG_COLOR)


def load_settings(path: Path = SETTINGS_PATH) -> UserSettings:
    """config.json 이 있으면 로드. 없거나 깨졌으면 기본값 반환.

    v3.1 → v3.2 마이그레이션. 이전 config.json 의 `canvas_size` 값이 있으면
    `canvas_w` / `canvas_h` 둘 다에 적용 (정사각 가정).
    """
    if not path.exists():
        logger.info(f"settings file not found at {path}; using defaults")
        return UserSettings()

    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"settings file {path} could not be parsed ({e}); using defaults")
        return UserSettings()

    valid_keys = {f.name for f in fields(UserSettings)}
    kwargs = {k: v for k, v in raw.items() if k in valid_keys}

    # v3.1 → v3.2. canvas_size 만 있던 이전 포맷 호환.
    if "canvas_size" in raw:
        if "canvas_w" not in raw:
            kwargs["canvas_w"] = raw["canvas_size"]
        if "canvas_h" not in raw:
            kwargs["canvas_h"] = raw["canvas_size"]

    try:
        return UserSettings(**kwargs).clamp()
    except Exception as e:
        logger.warning(f"settings file {path} had invalid types ({e}); using defaults")
        return UserSettings()


def save_settings(settings: UserSettings, path: Path = SETTINGS_PATH) -> None:
    """원자적 쓰기. tmp 파일에 쓰고 rename."""
    settings.clamp()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps(asdict(settings), indent=2, ensure_ascii=False)
    try:
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)
        logger.info(f"settings saved to {path}")
    except Exception:
        logger.exception("save_settings failed")
        if tmp.exists():
            try:
                tmp.unlink()
            except Exception:
                pass
