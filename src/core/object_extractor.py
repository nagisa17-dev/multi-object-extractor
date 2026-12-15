# 흰 배경 이미지에서 객체 bbox를 검출하는 모듈 (cv2 connectedComponents 사용).
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image

from src.constants import BG_COLOR
from src.core.alpha_extractor import background_level, is_white
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class BoundingBox:
    x: int
    y: int
    w: int
    h: int
    area: int
    centroid: tuple[float, float]
    label_id: int = 0  # cv2 connectedComponents 라벨. DetectionResult.labels 에서 픽셀 마스킹용.


@dataclass
class DetectionResult:
    """extract_objects 결과 묶음.

    - bboxes. 정렬된 BoundingBox 리스트.
    - labels. cv2 connectedComponents 의 라벨 배열 (HxW, dtype int32).
              labels[y, x] == bbox.label_id 인 픽셀이 그 객체에 속함.
              bbox 사각형이 겹쳐도 이 라벨로 자투리 픽셀을 정확히 분리 가능.
    """

    bboxes: list[BoundingBox]
    labels: np.ndarray


def extract_objects(
    image,
    white_threshold: int = 240,
    min_area_ratio: float = 0.001,
    max_area_ratio: float = 0.90,
    min_side_px: int = 30,
    open_kernel: int = 3,
    close_kernel: int = 5,
    row_tolerance: int = 50,
    split_kernel: int = 0,
    bg_color: tuple[int, int, int] = BG_COLOR,
) -> DetectionResult:
    """Detect object bounding boxes on solid-background (default white) or RGBA PIL.Image.

    Returns DetectionResult with bboxes (top-to-bottom, left-to-right) and the
    raw labels array so callers can mask per-object pixels even when bboxes overlap.
    """
    # L11: alpha-aware branch
    if image.mode == "RGBA":
        alpha = np.array(image.split()[3])
        mask = (alpha > 0).astype(np.uint8) * 255
        logger.debug("using alpha channel as mask (RGBA input)")
    else:
        # L6: PIL RGB -> cv2 BGR
        bgr = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
        if is_white(bg_color):
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        else:
            gray = background_level(bgr, bg_color)
        # pixels darker than white_threshold are "object"
        mask = (gray < white_threshold).astype(np.uint8) * 255

    # L8: morphology trade-off (open small to drop noise, close larger to fill holes)
    open_k = np.ones((open_kernel, open_kernel), np.uint8)
    close_k = np.ones((close_kernel, close_kernel), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, open_k)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, close_k)

    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)

    img_area = image.width * image.height
    min_area = img_area * min_area_ratio
    max_area = img_area * max_area_ratio

    # v3.5: 가는 연결부(끈, 헤일로 끝 등)로 붙은 객체 분리.
    if split_kernel > 1:
        labels, stats, centroids = _split_thin_bridges(
            mask, labels, stats, centroids, split_kernel, min_area
        )
        num_labels = len(stats)

    bboxes: list[BoundingBox] = []
    # L7: label 0 is background -- skip
    for label in range(1, num_labels):
        x, y, w, h, area = stats[label]
        if area < min_area:
            continue
        if area > max_area:
            continue
        if min(w, h) < min_side_px:
            continue
        cx, cy = centroids[label]
        bboxes.append(
            BoundingBox(
                x=int(x),
                y=int(y),
                w=int(w),
                h=int(h),
                area=int(area),
                centroid=(float(cx), float(cy)),
                label_id=int(label),
            )
        )

    # row-banded top-to-bottom, left-to-right ordering
    bboxes.sort(key=lambda b: (int(b.centroid[1] // row_tolerance), b.centroid[0]))

    logger.info(f"detected {len(bboxes)} objects (image {image.width}x{image.height})")
    return DetectionResult(bboxes=bboxes, labels=labels)


def _split_thin_bridges(
    mask: np.ndarray,
    labels: np.ndarray,
    stats: np.ndarray,
    centroids: np.ndarray,
    split_kernel: int,
    min_seed_area: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """폭이 split_kernel 미만인 연결부로만 이어진 객체를 나눈다.

    1. mask 를 split_kernel 로 erode -> 객체 몸통(seed)만 남고 가는 연결부는 끊김.
    2. 한 컴포넌트 안에 min_seed_area 이상인 seed 가 2개 이상이면, 원래 mask 안에서
       seed 를 1px 씩 키워(geodesic) 모든 픽셀을 가장 가까운 몸통에 배정.
       체인/헤일로처럼 가는 부분도 mask 로 이어진 쪽 객체에 붙는다.
    seed 가 1개 이하인 컴포넌트는 그대로 둔다 (과분할 방지).
    """
    k = np.ones((split_kernel, split_kernel), np.uint8)
    seeds = cv2.erode(mask, k)
    n_seed, seed_labels, seed_stats, _ = cv2.connectedComponentsWithStats(seeds, connectivity=8)

    # 원래 컴포넌트별 유효 seed 목록.
    per_comp: dict[int, list[int]] = {}
    for s in range(1, n_seed):
        if seed_stats[s, cv2.CC_STAT_AREA] < min_seed_area:
            continue
        sx, sy = seed_stats[s, 0], seed_stats[s, 1]
        # seed 의 아무 픽셀이나 하나로 소속 컴포넌트 확인.
        ys, xs = np.nonzero(seed_labels[sy:sy + seed_stats[s, 3], sx:sx + seed_stats[s, 2]] == s)
        comp = int(labels[sy + ys[0], sx + xs[0]])
        per_comp.setdefault(comp, []).append(s)

    to_split = {c: ss for c, ss in per_comp.items() if len(ss) >= 2}
    if not to_split:
        return labels, stats, centroids

    labels = labels.copy()
    new_stats = [row for row in stats]
    new_centroids = [row for row in centroids]
    next_id = len(stats)
    grow_k = np.ones((3, 3), np.uint8)

    for comp, seed_ids in to_split.items():
        x, y, w, h, _ = stats[comp]
        comp_mask = labels[y:y + h, x:x + w] == comp
        crop_seed = seed_labels[y:y + h, x:x + w]
        lab = np.zeros((h, w), np.uint16)
        for i, s in enumerate(seed_ids, start=1):
            lab[crop_seed == s] = i
        # geodesic growth inside comp_mask
        while True:
            grown = cv2.dilate(lab, grow_k)
            fill = (lab == 0) & comp_mask & (grown > 0)
            if not fill.any():
                break
            lab[fill] = grown[fill]

        region = labels[y:y + h, x:x + w]
        for i in range(1, len(seed_ids) + 1):
            part = lab == i
            ys, xs = np.nonzero(part)
            new_id = comp if i == 1 else next_id
            if i > 1:
                next_id += 1
                new_stats.append(None)
                new_centroids.append(None)
            region[part] = new_id
            new_stats[new_id] = np.array(
                [x + xs.min(), y + ys.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1, len(xs)],
                dtype=stats.dtype,
            )
            new_centroids[new_id] = np.array([x + xs.mean(), y + ys.mean()])
        logger.info(f"split component {comp} into {len(seed_ids)} objects (split_kernel={split_kernel})")

    return labels, np.array(new_stats), np.array(new_centroids)


_SHADOW_MIN_CHROMA = 30     # 배경색의 채널 차가 이보다 작으면(흰/회색/검정) 회색 객체와 구분이 안 돼 생략
_SHADOW_MIN_LEVEL = 0.55    # 배경 밝기의 이 비율보다 어두우면 그림자로 보지 않음
_SHADOW_TOLERANCE = 6       # 어두워진 배경색과의 채널별 허용 차이. 실측 그림자 3.5 이하, 하늘색 장식 8 이상
_SHADOW_EDGE_TOLERANCE = 14  # 확실한 그림자에서 2px 안쪽까지만 적용하는 느슨한 허용 차이 (압축 잡티)
_SHADOW_MIN_AREA_RATIO = 0.0002  # 이미지 면적 대비 이보다 작은 조각은 객체 무늬로 보고 남긴다


def flatten_shadow(image: Image.Image, bg_color: tuple[int, int, int]) -> Image.Image:
    """v3.8.1: 유채색 배경 위의 그림자(배경색이 어두워진 픽셀)를 배경색으로 되돌린 RGB 이미지.

    그림자를 객체로 보면 옆 객체와 이어지고, 결과 배경색을 바꿀 때 옛 배경색 테두리가 남는다.
    """
    if image.mode == "RGBA" or max(bg_color) - min(bg_color) < _SHADOW_MIN_CHROMA:
        return image
    arr = np.array(image.convert("RGB"))
    rgb = arr.astype(np.float32)
    bg = np.array(bg_color, np.float32)
    level = np.clip((rgb @ bg) / (bg @ bg), _SHADOW_MIN_LEVEL, 1.0)
    diff = np.abs(rgb - level[..., None] * bg).max(axis=2)

    _, regions, stats, _ = cv2.connectedComponentsWithStats(
        (diff <= _SHADOW_TOLERANCE).astype(np.uint8), connectivity=4
    )
    is_background = stats[:, cv2.CC_STAT_AREA] >= image.width * image.height * _SHADOW_MIN_AREA_RATIO
    is_background[0] = False
    background = is_background[regions]
    near = cv2.dilate(background.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    background |= near & (diff <= _SHADOW_EDGE_TOLERANCE)
    arr[background] = bg_color
    return Image.fromarray(arr)


_GRADIENT_TOLERANCE = 12     # 추정 배경색과 이 차이 이내면 배경
_SHADOW_MAX_SLOPE = 2.5      # 그림자는 완만하게 어두워진다. 이보다 가파르면 객체 윤곽
_SHADOW_RIM_PX = 5           # 윤곽에 붙은 그림자까지 지우는 폭
_SHADOW_MAX_DEPTH_RATIO = 0.03  # 긴 변 대비. 실측 그림자 0.023 이하, 배경색과 비슷한 머리카락 0.04


def flatten_gradient(image: Image.Image, bg_map: np.ndarray) -> Image.Image:
    """v3.10: 그라데이션 배경과 그 위의 그림자를 추정 배경색(bg_map)으로 정리한 RGB 이미지.

    배경색과 비슷한 객체(하늘색 머리카락 등)는 색으로 그림자와 구분되지 않는다. 그림자로 본 부분이
    객체 안으로 깊이 들어가면 그 객체는 그림자를 지우지 않고 그대로 둔다.
    """
    arr = np.array(image.convert("RGB"))
    rgb, bg = arr.astype(np.float32), bg_map.astype(np.float32)
    n, regions, stats, _ = cv2.connectedComponentsWithStats(
        (np.abs(rgb - bg).max(axis=2) <= _GRADIENT_TOLERANCE).astype(np.uint8), connectivity=4
    )
    big = stats[:, cv2.CC_STAT_AREA] >= image.width * image.height * _SHADOW_MIN_AREA_RATIO
    big[0] = False
    background = big[regions]

    level = np.clip((rgb * bg).sum(axis=2) / np.maximum((bg * bg).sum(axis=2), 1.0), _SHADOW_MIN_LEVEL, 1.0)
    tinted = np.abs(rgb - level[..., None] * bg).max(axis=2) <= _SHADOW_TOLERANCE
    gray = cv2.GaussianBlur(rgb.mean(axis=2), (0, 0), 1.5)
    slope = np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)) / 8

    # 배경에서 완만하게 이어지는 부분만 그림자로 본다.
    n, regions = cv2.connectedComponents(
        (background | (tinted & (slope < _SHADOW_MAX_SLOPE))).astype(np.uint8), connectivity=4
    )
    linked = np.zeros(n, bool)
    linked[np.unique(regions[background])] = True
    linked[0] = False
    shadow = linked[regions]
    size = _SHADOW_RIM_PX * 2 + 1
    shadow |= (cv2.dilate(shadow.astype(np.uint8), np.ones((size, size), np.uint8)) > 0) & tinted
    shadow &= ~background

    objects = (~background).astype(np.uint8)
    depth = cv2.distanceTransform(objects, cv2.DIST_L2, 5)
    n, regions, stats, _ = cv2.connectedComponentsWithStats(objects, connectivity=8)
    max_depth = max(image.size) * _SHADOW_MAX_DEPTH_RATIO
    for i in range(1, n):
        x, y, w, h = stats[i, :4]
        part = (slice(y, y + h), slice(x, x + w))
        here = shadow[part] & (regions[part] == i)
        if here.any() and np.percentile(depth[part][here], 99) > max_depth:
            shadow[part][here] = False
            logger.info(f"shadow kept for object at {x},{y} {w}x{h} (color too close to background)")
    background |= shadow
    arr[background] = bg_map[background]
    return Image.fromarray(arr)


_SPECK_MAX_RATIO = 0.0002  # crop 면적 대비 이보다 작은 안쪽 구멍만 객체로 메운다
_EDGE_BAND_PX = 2.0        # 원본 배경색이 섞였다고 보는 가장자리 폭
_MAX_CORE_DIST_PX = 5.0    # 이보다 안쪽 색이 멀면(아주 가는 부분) 보정하지 않음
_MIN_CORE_CONTRAST = 40.0  # 안쪽 색이 배경과 비슷하면 섞인 정도를 알 수 없음


def refine_cutout(cutout: Image.Image, bg_color: tuple[int, int, int]) -> Image.Image:
    """v3.8: 결과 배경색이 원본 배경색과 다를 때 누끼(RGBA)를 다듬는다.

    1. 객체 안쪽의 아주 작은 배경색 점(눈 하이라이트 등)은 객체로 보고 불투명하게 되돌린다.
       큰 구멍은 볼체인/고리 안쪽처럼 실제 배경일 때가 많아 그대로 뚫어 둔다.
    2. 가장자리 픽셀에 섞인 원본 배경색을 빼서 테두리에 옛 배경색 띠가 남지 않게 한다.
    """
    arr = np.array(cutout)
    rgb = arr[..., :3].astype(np.float32)
    alpha = arr[..., 3].copy()

    # 1. 비불투명 영역 중 crop 바깥과 이어지지 않은 작은 것만 메운다.
    see_through = cv2.copyMakeBorder(
        (alpha < 255).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1
    )
    _, regions, region_stats, _ = cv2.connectedComponentsWithStats(see_through, connectivity=4)
    speck = region_stats[:, cv2.CC_STAT_AREA] < alpha.size * _SPECK_MAX_RATIO
    speck[regions[0, 0]] = False
    alpha[speck[regions[1:-1, 1:-1]]] = 255

    # 2. 바깥 투명 영역에서 _EDGE_BAND_PX 안쪽 픽셀만 보정.
    padded = cv2.copyMakeBorder((alpha > 0).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    depth = cv2.distanceTransform(padded, cv2.DIST_L2, 5)[1:-1, 1:-1]
    edge = (depth > 0) & (depth <= _EDGE_BAND_PX)
    core = depth > _EDGE_BAND_PX
    if edge.any() and core.any():
        dist, nearest = cv2.distanceTransformWithLabels(
            (~core).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        core_rgb = np.zeros((int(nearest.max()) + 1, 3), np.float32)
        core_rgb[nearest[core]] = rgb[core]
        bg = np.broadcast_to(np.asarray(bg_color, np.float32), rgb.shape)
        axis = core_rgb[nearest] - bg
        contrast = np.linalg.norm(axis, axis=2)
        fix = edge & (dist <= _MAX_CORE_DIST_PX) & (contrast >= _MIN_CORE_CONTRAST)
        # 배경색(0) -> 안쪽 색(1) 축에서 이 픽셀이 어디쯤인지가 곧 불투명도.
        mix = np.clip(((rgb[fix] - bg[fix]) * axis[fix]).sum(axis=1) / contrast[fix] ** 2, 0.0, 1.0)
        rgb[fix] = np.clip(bg[fix] + (rgb[fix] - bg[fix]) / np.maximum(mix, 0.05)[:, None], 0, 255)
        alpha[fix] = np.round(mix * 255).astype(np.uint8)

    return Image.fromarray(np.dstack([rgb.round().astype(np.uint8), alpha]), mode="RGBA")


def nearest_label_mask(labels: np.ndarray, label_id: int) -> np.ndarray:
    """v3.9: 가장 가까운 객체가 label_id 인 픽셀 마스크. 배경과 그림자를 객체별로 나눌 때 쓴다."""
    empty = (labels == 0).astype(np.uint8)
    _, nearest = cv2.distanceTransformWithLabels(empty, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    owner = np.zeros(int(nearest.max()) + 1, dtype=labels.dtype)
    filled = empty == 0
    owner[nearest[filled]] = labels[filled]
    return owner[nearest] == label_id


def image_to_bgr_array(image):
    """L6: Convert PIL.Image (RGB or RGBA discarding alpha) to BGR ndarray.

    Centralizes the cv2 colorspace conversion so downstream modules (pipeline)
    can crop with plain numpy slicing without importing cv2 themselves.
    """
    return cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
