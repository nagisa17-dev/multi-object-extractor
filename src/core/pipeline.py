# 검출 -> 알파 -> 캔버스 합성 -> 저장의 전체 파이프라인을 오케스트레이션하는 모듈.
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Union

import numpy as np  # bridge PIL <-> ndarray. cv2 격리 규칙은 유지 (cv2 는 import 하지 않음).
from PIL import Image

from src.constants import (
    ACCEPTED_IMAGE_EXTS,
    AUTO_SELECT_MIN_REL_AREA,
    BG_COLOR,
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
from src.core.background import estimate_gradient
from src.core.image_processor import fit_to_canvas, load_image, save_image
from src.core.object_extractor import (
    BoundingBox,
    extract_objects,
    flatten_shadow,
    flatten_gradient,
    image_to_bgr_array,
    nearest_label_mask,
    refine_cutout,
)
from src.i18n import t
from src.utils.logger import get_logger

logger = get_logger(__name__)

_THUMB_CANVAS_SIZE = 200

Box = tuple[int, int, int, int]  # (x, y, w, h) 원본 좌표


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


Background = Union[tuple[int, int, int], np.ndarray]  # 단색 RGB 또는 픽셀별 RGB (그라데이션)


def _flatten_background(
    image: Image.Image, source_bg: tuple[int, int, int]
) -> tuple[Image.Image, Background]:
    """(배경과 그림자를 정리한 이미지, 배경색). 그라데이션이면 source_bg 대신 추정한 배경을 쓴다."""
    gradient = estimate_gradient(image)
    if gradient is not None:
        return flatten_gradient(image, gradient), gradient
    return flatten_shadow(image, source_bg), source_bg


def _fit_original(
    image: Image.Image,
    box: Box,
    label_id: int,
    labels: Optional[np.ndarray],
    source_bg: Background,
    canvas_w: int,
    canvas_h: int,
    fill_ratio: float,
) -> Image.Image:
    """v3.9: 배경 교체를 끈 결과. 객체 주변의 원본 배경과 그림자를 캔버스 전체에 그대로 담는다.

    다른 객체 쪽에 더 가까운 픽셀과 이미지 밖은 source_bg 로 채운다.
    직접 그린 영역(label_id 0)은 그 영역 안만 원본을 쓴다.
    """
    x, y, w, h = box
    scale = min(canvas_w * fill_ratio / w, canvas_h * fill_ratio / h)
    win_w, win_h = max(1, round(canvas_w / scale)), max(1, round(canvas_h / scale))
    left, top = round(x + w / 2 - win_w / 2), round(y + h / 2 - win_h / 2)

    x1, y1 = max(0, left), max(0, top)
    x2, y2 = min(image.width, left + win_w), min(image.height, top + win_h)
    arr = np.array(image.crop((x1, y1, x2, y2)).convert("RGB"))
    if labels is not None and label_id:
        near = labels[y1:y2, x1:x2]
        keep = nearest_label_mask(near, label_id)
    else:
        keep = np.zeros(arr.shape[:2], bool)
        keep[y - y1:y + h - y1, x - x1:x + w - x1] = True
    if isinstance(source_bg, np.ndarray):
        fill = source_bg[y1:y2, x1:x2]
        arr[~keep] = fill[~keep]
        pad = ((y1 - top, top + win_h - y2), (x1 - left, left + win_w - x2), (0, 0))
        window = Image.fromarray(np.pad(fill, pad, mode="edge"))
    else:
        arr[~keep] = source_bg
        window = Image.new("RGB", (win_w, win_h), source_bg)
    window.paste(Image.fromarray(arr), (x1 - left, y1 - top))
    return window.resize((canvas_w, canvas_h), Image.LANCZOS)


def _compose(
    image: Image.Image,
    flat: Image.Image,
    box: Box,
    label_id: int,
    labels: Optional[np.ndarray],
    *,
    canvas_w: int,
    canvas_h: int,
    fill_ratio: float,
    source_bg: Background,
    output_bg: tuple[int, int, int],
    keep_background: bool,
) -> tuple[Image.Image, Image.Image]:
    """영역 하나를 잘라 (preview, thumbnail) 을 만든다.

    label_id 가 0 이 아니면 그 라벨의 픽셀만, 0 이면(직접 그린 영역) 영역 전체를 대상으로 한다.
    """
    x, y, w, h = box
    if labels is not None and label_id:
        # v3: per-object component mask -- bbox 가 겹쳐도 다른 객체 픽셀은 마스킹.
        mask = labels[y:y + h, x:x + w] == label_id
    else:
        mask = np.ones((h, w), bool)

    # 썸네일은 UI 그리드용 정사각 ~200px 고정.
    sizes = ((canvas_w, canvas_h), (_THUMB_CANVAS_SIZE, _THUMB_CANVAS_SIZE))
    if keep_background and image.mode != "RGBA":   # 투명 이미지는 유지할 배경이 없다
        preview, thumb = (
            _fit_original(image, box, label_id, labels, source_bg, cw, ch, fill_ratio)
            for cw, ch in sizes
        )
        return preview, thumb

    crop = flat.crop((x, y, x + w, y + h))
    if image.mode == "RGBA":
        rgba_pil = create_alpha(np.array(crop), component_mask=mask)
    else:
        gradient = isinstance(source_bg, np.ndarray)
        crop_bg = source_bg[y:y + h, x:x + w] if gradient else source_bg
        rgba_pil = create_alpha(image_to_bgr_array(crop), component_mask=mask, bg_color=crop_bg)
        if gradient or output_bg != source_bg:
            rgba_pil = refine_cutout(rgba_pil, crop_bg)
    preview, thumb = (
        fit_to_canvas(rgba_pil, canvas_w=cw, canvas_h=ch, fill_ratio=fill_ratio, bg_color=output_bg)
        for cw, ch in sizes
    )
    return preview, thumb


def _small_warning(w: int, h: int) -> Optional[str]:
    return t("warn_small", w=w, h=h) if max(w, h) < SMALL_OBJECT_WARN_PX else None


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
    source_bg: tuple[int, int, int] = BG_COLOR,
    output_bg: tuple[int, int, int] = BG_COLOR,
    keep_background: bool = False,
) -> ExtractionResult:
    """Full extraction pipeline.

    canvas_w / canvas_h / fill_ratio 는 v3 사용자 설정. canvas_size 인자는 정사각 단일
    값 시대의 호환 경로.
    source_bg 는 원본에서 배경으로 볼 색, output_bg 는 결과 캔버스 색 (v3.8, RGB).
    keep_background 면 배경을 바꾸지 않고 원본 배경을 그대로 둔다 (v3.9, output_bg 무시).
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
    flat, background = _flatten_background(image, source_bg)
    detection = extract_objects(
        flat,
        white_threshold=white_threshold,
        min_area_ratio=MIN_AREA_RATIO,
        max_area_ratio=MAX_AREA_RATIO,
        min_side_px=MIN_SIDE_PX,
        open_kernel=open_kernel,
        close_kernel=close_kernel,
        row_tolerance=ROW_TOLERANCE,
        split_kernel=split_kernel,
        bg_color=background,
    )
    bboxes = detection.bboxes
    labels = detection.labels
    if not bboxes:
        raise ValueError(t("no_objects"))

    stem = Path(input_path).stem
    # 로고/문구처럼 주요 객체보다 훨씬 작은 것은 기본 선택 해제.
    max_area = max(b.area for b in bboxes)
    results: list[ObjectResult] = []
    total = len(bboxes)

    for i, bbox in enumerate(bboxes):
        cb(t("prog_object", i=i + 1, n=total), 0.3 + 0.6 * (i / total))

        preview, thumb = _compose(
            image, flat, (bbox.x, bbox.y, bbox.w, bbox.h), bbox.label_id, labels,
            canvas_w=canvas_w, canvas_h=canvas_h, fill_ratio=fill_ratio,
            source_bg=background, output_bg=output_bg, keep_background=keep_background,
        )

        results.append(
            ObjectResult(
                index=i,
                bbox=bbox,
                preview=preview,
                thumbnail=thumb,
                suggested_filename=f"{stem}_obj{i + 1:02d}.png",
                warning=_small_warning(bbox.w, bbox.h),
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
    source_bg: tuple[int, int, int] = BG_COLOR,
    output_bg: tuple[int, int, int] = BG_COLOR,
    keep_background: bool = False,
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
                source_bg=source_bg,
                output_bg=output_bg,
                keep_background=keep_background,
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
    source_bg: tuple[int, int, int] = BG_COLOR,
    output_bg: tuple[int, int, int] = BG_COLOR,
    keep_background: bool = False,
) -> ObjectResult:
    """사용자가 직접 조정/추가한 영역(x, y, w, h)으로 객체 하나를 다시 만든다.

    자동 검출과 달리 컴포넌트 라벨 마스크가 없으므로 영역 안의 배경색이 아닌 픽셀을 모두 포함한다.
    index / suggested_filename 은 renumber_objects 가 채운다.
    """
    image = result.source_image
    x, y, w, h = (int(v) for v in box)
    x = max(0, min(x, image.width - 1))
    y = max(0, min(y, image.height - 1))
    w = max(1, min(w, image.width - x))
    h = max(1, min(h, image.height - y))

    # 그림자 판정은 주변 배경이 필요하므로 자르기 전에 전체 이미지로 한다.
    flat, background = _flatten_background(image, source_bg)
    preview, thumb = _compose(
        image, flat, (x, y, w, h), 0, None,
        canvas_w=canvas_w, canvas_h=canvas_h, fill_ratio=fill_ratio,
        source_bg=background, output_bg=output_bg, keep_background=keep_background,
    )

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
        warning=_small_warning(w, h),
        auto_selected=True,
    )


def renumber_objects(result: ExtractionResult) -> None:
    """현재 순서대로 index 와 파일명({stem}_objNN.png)을 다시 매긴다 (추가/삭제 후)."""
    stem = Path(result.source_path).stem
    for i, obj in enumerate(result.objects):
        obj.index = i
        obj.suggested_filename = f"{stem}_obj{i + 1:02d}.png"
