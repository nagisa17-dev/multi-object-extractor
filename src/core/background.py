# 이미지 테두리에서 그라데이션 배경을 추정하는 모듈 (numpy 만 사용).
from typing import Optional

import numpy as np
from PIL import Image

from src.utils.logger import get_logger

logger = get_logger(__name__)

_DEGREE = 3              # 배경색을 (x, y) 의 3차 다항식으로 근사 (선형/대각선/완만한 원형)
_GRID = 125              # 추정에 쓰는 축소 격자의 긴 변
_INLIER_TOLERANCE = 6    # 추정 배경색과 이 차이 이내면 배경 픽셀로 본다
_MIN_BORDER_INLIER = 0.8  # 테두리의 이 비율 이상이 설명되어야 그라데이션으로 인정
_MIN_RANGE = 12          # 테두리 배경색 변화폭이 이보다 작으면 단색 배경 (실측. 단색 1 이하, 그라데이션 55)


def _powers(n: int, grid: int) -> np.ndarray:
    v = np.linspace(-1.0, 1.0, n)[:: max(1, grid)]
    return np.stack([v ** k for k in range(_DEGREE + 1)], axis=1)


def estimate_gradient(image: Image.Image) -> Optional[np.ndarray]:
    """배경이 그라데이션이면 픽셀별 배경색 (HxWx3 uint8, RGB), 단색이거나 알 수 없으면 None."""
    if image.mode == "RGBA":
        return None
    arr = np.asarray(image.convert("RGB"))
    h, w = arr.shape[:2]
    step = max(1, max(h, w) // _GRID)
    small = arr[::step, ::step].astype(np.float64)
    sh, sw = small.shape[:2]
    py, px = _powers(h, step), _powers(w, step)
    pairs = [(i, j) for i in range(_DEGREE + 1) for j in range(_DEGREE + 1 - i)]
    terms = np.stack([np.outer(py[:, j], px[:, i]).ravel() for i, j in pairs], axis=1)
    colors = small.reshape(-1, 3)

    border = np.zeros((sh, sw), bool)
    m = max(2, sh // 40)
    border[:m] = border[-m:] = True
    border[:, :m] = border[:, -m:] = True
    border = border.ravel()

    # 테두리에 걸친 객체/로고에 끌려가지 않도록 오차가 큰 점의 가중치를 줄여 가며 맞춘다.
    bt, bc = terms[border], colors[border]
    weight = np.ones(len(bt))
    for _ in range(30):
        root = np.sqrt(weight)[:, None]
        coef = np.linalg.lstsq(bt * root, bc * root, rcond=None)[0]
        fitted = bt @ coef
        error = np.abs(bc - fitted).max(axis=1)
        weight = 1.0 / np.maximum(error, 1.0)
    inlier = float((error <= _INLIER_TOLERANCE).mean())
    color_range = float(np.ptp(fitted, axis=0).max())
    if inlier < _MIN_BORDER_INLIER or color_range < _MIN_RANGE:
        return None

    # 안쪽 배경까지 포함해 다시 맞춘다.
    for _ in range(5):
        near = np.abs(colors - terms @ coef).max(axis=1) <= _INLIER_TOLERANCE
        coef = np.linalg.lstsq(terms[near], colors[near], rcond=None)[0]

    full_y, full_x = _powers(h, 1), _powers(w, 1)
    out = np.empty((h, w, 3), np.uint8)
    for ch in range(3):
        grid = np.zeros((_DEGREE + 1, _DEGREE + 1))
        for (i, j), c in zip(pairs, coef[:, ch]):
            grid[j, i] = c
        out[..., ch] = np.clip(np.rint(full_y @ grid @ full_x.T), 0, 255)
    logger.info(f"gradient background: range={color_range:.0f} border_inlier={inlier:.2f}")
    return out
