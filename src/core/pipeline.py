# 검출 -> 알파 -> 캔버스 합성 -> 저장의 전체 파이프라인을 오케스트레이션하는 모듈.
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np  # bridge PIL <-> ndarray. cv2 격리 규칙은 유지 (cv2 는 import 하지 않음).

from src.constants import (
    ACCEPTED_IMAGE_EXTS,
    AUTO_SELECT_MIN_REL_AREA,
    CANVAS_H_DEFAULT,
    CANVAS_W_DEFAULT,
    FILL_RATIO,
    MAX_AREA_RATIO,
    MIN_AREA_RATIO,
    MIN_SIDE_PX,
    MORPH_CLOSE_KERNEL,
    MORPH_OPEN_KERNEL,
    ROW_TOLERANCE,
    SMALL_OBJECT_WARN_PX,
    SPLIT_KERNEL,
    SUBFOLDER_SUFFIX,
    WHITE_THRESHOLD,
)
from src.core.alpha_extractor import create_alpha
from src.core.image_processor import fit_to_canvas, load_image, save_image
from src.core.object_extractor import BoundingBox, extract_objects, image_to_bgr_array
from src.i18n import t
from src.utils.logger import get_logger

logger = get_logger(__name__)

_THUMB_CANVAS_SIZE = 200


@dataclass
class ObjectResult:
    index: int
    bbox: BoundingBox
    preview: object              # PIL.Image canvas_size x canvas_size RGB
    thumbnail: object            # PIL.Image ~200px RGB for gallery
    suggested_filename: str
    warning: Optional[str] = None
    auto_selected: bool = True   # v3.5: 갤러리 기본 체크 / 일괄 처리 저장 대상


@dataclass
class ExtractionResult:
    source_path: str
    objects: list[ObjectResult]
    source_image: object         # original PIL.Image (for overlay rendering)


def _noop_progress(message: str, ratio: float) -> None:
    pass


def extract_and_compose(
    input_path: str,
    progress_cb: Optional[Callable[[str, float], None]] = None,
    white_threshold: int = WHITE_THRESHOLD,
    open_kernel: int = MORPH_OPEN_KERNEL,
    close_kernel: int = MORPH_CLOSE_KERNEL,
    canvas_w: int = CANVAS_W_DEFAULT,
    canvas_h: int = CANVAS_H_DEFAULT,
    fill_ratio: float = FILL_RATIO,
    canvas_size: int | None = None,  # 하위 호환. 주면 canvas_w / canvas_h 양쪽에 적용.
    split_kernel: int = SPLIT_KERNEL,
) -> ExtractionResult:
    """Full extraction pipeline.

    canvas_w / canvas_h / fill_ratio 는 v3 사용자 설정. canvas_size 인자는 정사각 단일
    값 시대의 호환 경로.
    Returns ExtractionResult with per-object previews + thumbnails.
    """
    if canvas_size is not None:
        canvas_w = canvas_size
        canvas_h = canvas_size
    cb = progress_cb or _noop_progress

    cb(t("prog_reading"), 0.05)
    image = load_image(input_path)
    logger.info(f"loaded {input_path} mode={image.mode} size={image.size}")

    cb(t("prog_detecting"), 0.20)
    detection = extract_objects(
        image,
        white_threshold=white_threshold,
        min_area_ratio=MIN_AREA_RATIO,
        max_area_ratio=MAX_AREA_RATIO,
        min_side_px=MIN_SIDE_PX,
        open_kernel=open_kernel,
        close_kernel=close_kernel,
        row_tolerance=ROW_TOLERANCE,
        split_kernel=split_kernel,
    )
    bboxes = detection.bboxes
    labels = detection.labels
    if not bboxes:
        raise ValueError(t("no_objects"))

    # L6: cache a BGR view of the image once for cropping (only if non-RGBA path used)
    bgr_array = None
    if image.mode != "RGBA":
        bgr_array = image_to_bgr_array(image)

    stem = Path(input_path).stem
    # 로고/문구처럼 주요 객체보다 훨씬 작은 것은 기본 선택 해제.
    max_area = max(b.area for b in bboxes)
    results: list[ObjectResult] = []
    total = len(bboxes)

    for i, bbox in enumerate(bboxes):
        cb(t("prog_object", i=i + 1, n=total), 0.3 + 0.6 * (i / total))

        # v3: per-object component mask -- bbox 가 겹쳐도 다른 객체 픽셀은 마스킹.
        cropped_labels = labels[bbox.y:bbox.y + bbox.h, bbox.x:bbox.x + bbox.w]
        component_mask = (cropped_labels == bbox.label_id)

        if image.mode == "RGBA":
            cropped_pil = image.crop((bbox.x, bbox.y, bbox.x + bbox.w, bbox.y + bbox.h))
            rgba_arr = np.array(cropped_pil)
            rgba_pil = create_alpha(rgba_arr, component_mask=component_mask)
        else:
            cropped_bgr = bgr_array[bbox.y:bbox.y + bbox.h, bbox.x:bbox.x + bbox.w]
            rgba_pil = create_alpha(cropped_bgr, component_mask=component_mask)

        preview = fit_to_canvas(
            rgba_pil, canvas_w=canvas_w, canvas_h=canvas_h, fill_ratio=fill_ratio
        )
        # 썸네일은 UI 그리드용 정사각 ~200px 고정.
        thumb = fit_to_canvas(
            rgba_pil,
            canvas_w=_THUMB_CANVAS_SIZE,
            canvas_h=_THUMB_CANVAS_SIZE,
            fill_ratio=fill_ratio,
        )

        warning = None
        if max(bbox.w, bbox.h) < SMALL_OBJECT_WARN_PX:
            warning = t("warn_small", w=bbox.w, h=bbox.h)

        results.append(
            ObjectResult(
                index=i,
                bbox=bbox,
                preview=preview,
                thumbnail=thumb,
                suggested_filename=f"{stem}_obj{i + 1:02d}.png",
                warning=warning,
                auto_selected=bbox.area >= max_area * AUTO_SELECT_MIN_REL_AREA,
            )
        )

    cb(t("prog_done"), 1.0)
    return ExtractionResult(source_path=str(input_path), objects=results, source_image=image)


def save_selected(
    result: ExtractionResult,
    selected_indices: list[int],
    output_dir: str,
    format: str = "PNG",
) -> list[str]:
    """Save the previews for selected indices to output_dir. Returns list of written paths."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    fmt = format.upper()
    ext = ".jpg" if fmt == "JPG" else ".png"

    saved: list[str] = []
    for idx in selected_indices:
        if idx < 0 or idx >= len(result.objects):
            logger.warning(f"skipping out-of-range index {idx}")
            continue
        obj = result.objects[idx]
        # swap extension to match format
        filename = Path(obj.suggested_filename).with_suffix(ext).name
        out_path = out_dir / filename
        save_image(obj.preview, str(out_path), format=fmt)
        saved.append(str(out_path))
        logger.info(f"saved: {out_path}")

    return saved


# ---------------------------------------------------------------- v3.4 batch helpers


@dataclass
class BatchResult:
    saved: list[str]                    # 저장된 파일 경로 전체
    failed: list[tuple[str, str]]       # (입력 경로, 에러 메시지)
    processed: int                      # 성공한 입력 이미지 수


def resolve_save_dir(base_dir: str | Path, source_path: str | Path, use_subfolder: bool) -> Path:
    """저장 폴더 결정. use_subfolder 면 base_dir / '{원본stem}_objects'."""
    base = Path(base_dir)
    if not use_subfolder:
        return base
    return base / f"{Path(source_path).stem}{SUBFOLDER_SUFFIX}"


def collect_image_paths(paths: list[str]) -> list[Path]:
    """파일/폴더 목록 -> 지원 확장자 이미지 경로 목록. 폴더는 바로 아래 파일만 (비재귀).

    순서는 입력 순서를 유지하고 폴더 내부는 이름순. 중복 제거.
    """
    out: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        key = str(p.resolve()).lower()
        if p.is_file() and p.suffix.lower() in ACCEPTED_IMAGE_EXTS and key not in seen:
            seen.add(key)
            out.append(p)

    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.iterdir(), key=lambda c: c.name.lower()):
                _add(child)
        else:
            _add(p)
    return out


def process_batch(
    paths: list[Path],
    *,
    canvas_w: int = CANVAS_W_DEFAULT,
    canvas_h: int = CANVAS_H_DEFAULT,
    fill_ratio: float = FILL_RATIO,
    close_kernel: int = MORPH_CLOSE_KERNEL,
    split_kernel: int = SPLIT_KERNEL,
    format: str = "PNG",
    use_subfolder: bool = False,
    progress_cb: Optional[Callable[[str, float], None]] = None,
) -> BatchResult:
    """여러 이미지를 순서대로 처리해 자동 선택된 객체(auto_selected)를 각 원본 폴더에 저장.

    한 장이 실패해도 나머지는 계속 진행하고 실패 목록에 기록.
    """
    cb = progress_cb or _noop_progress
    saved: list[str] = []
    failed: list[tuple[str, str]] = []
    processed = 0
    n = len(paths)
    for i, path in enumerate(paths):
        cb(t("prog_batch", i=i + 1, n=n, name=path.name), i / max(1, n))
        try:
            result = extract_and_compose(
                str(path),
                canvas_w=canvas_w,
                canvas_h=canvas_h,
                fill_ratio=fill_ratio,
                close_kernel=close_kernel,
                split_kernel=split_kernel,
            )
            out_dir = resolve_save_dir(path.parent, path, use_subfolder)
            picks = [i for i, o in enumerate(result.objects) if o.auto_selected]
            saved += save_selected(result, picks, str(out_dir), format=format)
            processed += 1
        except Exception as e:
            logger.exception(f"batch item failed: {path}")
            failed.append((str(path), str(e)))
    cb(t("prog_done"), 1.0)
    return BatchResult(saved=saved, failed=failed, processed=processed)


# ---------------------------------------------------------------- v3.6 manual box edit


def compose_box(
    result: ExtractionResult,
    box: tuple[int, int, int, int],
    canvas_w: int = CANVAS_W_DEFAULT,
    canvas_h: int = CANVAS_H_DEFAULT,
    fill_ratio: float = FILL_RATIO,
) -> ObjectResult:
    """사용자가 직접 조정/추가한 영역(x, y, w, h)으로 객체 하나를 다시 만든다.

    자동 검출과 달리 컴포넌트 라벨 마스크가 없으므로 영역 안의 비흰색 픽셀을 모두 포함한다.
    index / suggested_filename 은 renumber_objects 가 채운다.
    """
    image = result.source_image
    x, y, w, h = (int(v) for v in box)
    x = max(0, min(x, image.width - 1))
    y = max(0, min(y, image.height - 1))
    w = max(1, min(w, image.width - x))
    h = max(1, min(h, image.height - y))

    crop = image.crop((x, y, x + w, y + h))
    if image.mode == "RGBA":
        rgba_pil = create_alpha(np.array(crop))
    else:
        rgba_pil = create_alpha(image_to_bgr_array(crop))

    preview = fit_to_canvas(rgba_pil, canvas_w=canvas_w, canvas_h=canvas_h, fill_ratio=fill_ratio)
    thumb = fit_to_canvas(
        rgba_pil, canvas_w=_THUMB_CANVAS_SIZE, canvas_h=_THUMB_CANVAS_SIZE, fill_ratio=fill_ratio
    )
    warning = None
    if max(w, h) < SMALL_OBJECT_WARN_PX:
        warning = t("warn_small", w=w, h=h)

    bbox = BoundingBox(
        x=x, y=y, w=w, h=h, area=w * h, centroid=(x + w / 2, y + h / 2), label_id=0
    )
    logger.info(f"manual box composed: {x},{y} {w}x{h}")
    return ObjectResult(
        index=0,
        bbox=bbox,
        preview=preview,
        thumbnail=thumb,
        suggested_filename="",
        warning=warning,
        auto_selected=True,
    )


def renumber_objects(result: ExtractionResult) -> None:
    """현재 순서대로 index 와 파일명({stem}_objNN.png)을 다시 매긴다 (추가/삭제 후)."""
    stem = Path(result.source_path).stem
    for i, obj in enumerate(result.objects):
        obj.index = i
        obj.suggested_filename = f"{stem}_obj{i + 1:02d}.png"
