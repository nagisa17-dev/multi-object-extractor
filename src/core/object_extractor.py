# 흰 배경 이미지에서 객체 bbox를 검출하는 모듈 (cv2 connectedComponents 사용).
from dataclasses import dataclass, field

import cv2
import numpy as np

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
) -> DetectionResult:
    """Detect object bounding boxes on white-background (or RGBA) PIL.Image.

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
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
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


def image_to_bgr_array(image):
    """L6: Convert PIL.Image (RGB or RGBA discarding alpha) to BGR ndarray.

    Centralizes the cv2 colorspace conversion so downstream modules (pipeline)
    can crop with plain numpy slicing without importing cv2 themselves.
    """
    return cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
