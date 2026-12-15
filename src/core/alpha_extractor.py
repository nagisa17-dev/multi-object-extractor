# 잘라낸 객체 영역에 부드러운 알파 채널을 생성하는 모듈 (PIL/numpy 만 사용).
import numpy as np
from PIL import Image

from src.constants import ALPHA_SOFT_HIGH, ALPHA_SOFT_LOW, BG_COLOR
from src.utils.logger import get_logger

logger = get_logger(__name__)


def is_white(bg_color) -> bool:
    """흰색 단색 배경인지. 픽셀별 배경색 배열(그라데이션)이면 False."""
    return not isinstance(bg_color, np.ndarray) and tuple(bg_color) == BG_COLOR


def background_level(bgr: np.ndarray, bg_color: tuple[int, int, int]) -> np.ndarray:
    """v3.8: 배경색에 가까울수록 255 인 HxW 배열 (255 - 채널별 최대 차이).

    흰 배경의 gray 값과 같은 척도라 WHITE_THRESHOLD / ALPHA_SOFT_* 를 그대로 쓸 수 있다.
    bg_color 는 RGB 튜플 또는 픽셀별 RGB 배열 (HxWx3, v3.10). bgr 은 BGR 순서 (L6).
    """
    bg_bgr = np.asarray(bg_color, dtype=np.int16)[..., ::-1]
    return 255 - np.abs(bgr.astype(np.int16) - bg_bgr).max(axis=2)


def create_alpha(cropped_bgr_or_rgba, component_mask=None, bg_color=BG_COLOR):
    """Generate soft alpha for a cropped region.

    Input.
      cropped_bgr_or_rgba: numpy ndarray, either BGR (HxWx3) -- assumed white
        background -- or RGBA (HxWx4) -- alpha is preserved as-is.
      component_mask: optional numpy ndarray (HxW) same size as the crop. When
        provided, pixels where the mask is zero/False become FULLY TRANSPARENT
        regardless of color. This is used to drop fragments of overlapping bboxes
        of OTHER objects -- only the current object's connected component pixels
        stay visible.
      bg_color: RGB background color to remove (BGR input only). Default white.

    Output: PIL.Image in RGBA mode.
    """
    arr = np.asarray(cropped_bgr_or_rgba)

    if arr.ndim == 3 and arr.shape[2] == 4:
        # already RGBA -- optionally narrow by component_mask, then wrap into PIL
        if component_mask is not None:
            mask_bool = _coerce_mask(component_mask, arr.shape[:2])
            rgba = arr.copy()
            rgba[..., 3] = np.where(mask_bool, rgba[..., 3], 0)
            return Image.fromarray(rgba, mode="RGBA")
        return Image.fromarray(arr, mode="RGBA")

    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"create_alpha expects BGR (HxWx3) or RGBA (HxWx4), got shape {arr.shape}")

    bgr = arr
    # L6: cv2 BGR ordering. Convert to RGB and grayscale via numpy (no cv2 import here).
    rgb = bgr[:, :, ::-1]  # BGR -> RGB
    if is_white(bg_color):
        # ITU-R BT.601 luma matches cv2.COLOR_BGR2GRAY
        gray = (0.114 * bgr[:, :, 0] + 0.587 * bgr[:, :, 1] + 0.299 * bgr[:, :, 2]).astype(np.float32)
    else:
        gray = background_level(bgr, bg_color).astype(np.float32)

    low = float(ALPHA_SOFT_LOW)
    high = float(ALPHA_SOFT_HIGH)
    span = max(high - low, 1.0)

    # gray >= high -> 0 (transparent), gray <= low -> 255 (opaque), linear ramp between
    alpha = np.where(
        gray >= high,
        0.0,
        np.where(
            gray <= low,
            255.0,
            255.0 * (high - gray) / span,
        ),
    ).astype(np.uint8)

    if component_mask is not None:
        mask_bool = _coerce_mask(component_mask, alpha.shape)
        alpha = np.where(mask_bool, alpha, 0).astype(np.uint8)

    rgba = np.dstack([rgb, alpha]).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def _coerce_mask(mask, expected_shape: tuple[int, int]) -> np.ndarray:
    """Validate + coerce a component mask into a boolean HxW array matching the crop."""
    m = np.asarray(mask)
    if m.shape != expected_shape:
        raise ValueError(
            f"component_mask shape {m.shape} does not match crop shape {expected_shape}"
        )
    return m.astype(bool, copy=False)
