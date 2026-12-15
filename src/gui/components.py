# 드롭존, 상태바 등 재사용 GUI 위젯 모음.
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Callable

from PIL import Image, ImageTk

from src.i18n import t
from src.utils.logger import get_logger

logger = get_logger(__name__)


_HEADER_FONT_FAMILIES = ("Pretendard", "Segoe UI", "Malgun Gothic")

# v3.6: 미리보기 영역 편집
_HANDLE_PX = 6          # 변/모서리 잡기 허용 거리 (화면 px)
_MIN_NEW_BOX_PX = 8     # 이보다 작게 그린 새 영역은 무시 (화면 px, 클릭 오인 방지)
_BOX_COLOR = "#dc1e1e"
_BOX_SEL_COLOR = "#1e6fff"
_DELETE_COLOR = "#e07000"
_CURSORS = {
    "move": "fleur",
    "n": "sb_v_double_arrow",
    "s": "sb_v_double_arrow",
    "e": "sb_h_double_arrow",
    "w": "sb_h_double_arrow",
    "nw": "size_nw_se",
    "se": "size_nw_se",
    "ne": "size_ne_sw",
    "sw": "size_ne_sw",
}


def _pick_font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    """Pick the first available font family from preferred list."""
    try:
        from tkinter import font as tkfont

        available = set(tkfont.families())
        for family in _HEADER_FONT_FAMILIES:
            if family in available:
                return (family, size, weight)
    except Exception:
        pass
    return ("Segoe UI", size, weight)


# tkinterdnd2 is optional; fallback to file picker only.
try:
    from tkinterdnd2 import DND_FILES  # type: ignore

    _DND_AVAILABLE = True
except Exception:
    DND_FILES = None  # type: ignore
    _DND_AVAILABLE = False
    logger.warning("tkinterdnd2 not available -- drag and drop disabled, file picker only")


class DropZone(ttk.Frame):
    """File drop and file-picker dual mode. Also renders source preview with bbox overlay.

    v3.6: 미리보기에서 영역을 마우스로 편집. 변경은 on_box_edit(op, idx, box) 로 알린다.
      op = "change" (idx, box) / "add" (None, box) / "delete" ([idx, ...], None).
      v3.11: 우클릭 드래그는 닿은 영역을 한꺼번에 delete 한다.
      box = (x, y, w, h) 원본 좌표.
    """

    def __init__(
        self,
        parent,
        on_file: Callable[[str], None],
        on_files: Callable[[list[Path]], None] | None = None,
        on_box_edit: Callable[[str, int | list[int] | None, tuple[int, int, int, int] | None], None] | None = None,
        **kw,
    ) -> None:
        super().__init__(parent, **kw)
        self._on_file = on_file
        self._on_files = on_files  # v3.4: 2장 이상 / 폴더 입력 시 일괄 처리
        self._on_box_edit = on_box_edit
        self._preview_photo: ImageTk.PhotoImage | None = None
        self._photo_key: tuple | None = None
        self._source_image: Image.Image | None = None
        self._boxes: list[list[int]] = []   # [x, y, w, h] 원본 좌표
        self._sel: int | None = None
        self._drag: dict | None = None
        self._editable = True
        self._on_color: Callable[[tuple[int, int, int] | None], None] | None = None  # v3.8: 스포이드 대기 중
        self._scale = 1.0
        self._ox = 0
        self._oy = 0
        self._mode = "idle"

        # outer container with padding and dashed-like border (use ttk.Frame + relief)
        self.configure(padding=4)

        # canvas hosts both idle hint and preview image, drawn on resize
        self._canvas = tk.Canvas(
            self,
            highlightthickness=2,
            highlightbackground="#bcbcc4",
            background="#fafafb",
            bd=0,
        )
        self._canvas.pack(fill="both", expand=True)

        # idle: 클릭 = 파일 선택. preview: 드래그 = 영역 편집, 빈 곳 더블클릭 = 파일 선택.
        self._canvas.bind("<Button-1>", self._on_press)
        self._canvas.bind("<B1-Motion>", self._on_motion)
        self._canvas.bind("<ButtonRelease-1>", self._on_release)
        self._canvas.bind("<Double-Button-1>", self._on_double)
        self._canvas.bind("<Button-3>", self._on_delete_press)
        self._canvas.bind("<B3-Motion>", self._on_motion)
        self._canvas.bind("<ButtonRelease-3>", self._on_release)
        self._canvas.bind("<Motion>", self._on_hover)
        self._canvas.bind("<Delete>", self._on_delete_key)
        self._canvas.bind("<BackSpace>", self._on_delete_key)
        self._canvas.bind("<Escape>", lambda _e: self._finish_pick(None))
        self._canvas.bind("<Configure>", self._on_resize)

        if _DND_AVAILABLE:
            try:
                self._canvas.drop_target_register(DND_FILES)  # type: ignore[attr-defined]
                self._canvas.dnd_bind("<<Drop>>", self._on_drop)  # type: ignore[attr-defined]
            except Exception:
                logger.exception("failed to register drag-and-drop target")

        self.show_idle()

    # ------------------------------------------------------------------ public

    def show_idle(self) -> None:
        """Render the empty drop hint state."""
        self._mode = "idle"
        self._on_color = None
        self._source_image = None
        self._boxes = []
        self._sel = None
        self._drag = None
        self._preview_photo = None
        self._photo_key = None
        self._canvas.configure(cursor="hand2")
        self._redraw()

    def show_preview(self, source_image: Image.Image, bboxes) -> None:
        """Render the source image with bbox overlay (editable)."""
        self._mode = "preview"
        self._on_color = None
        self._source_image = source_image
        self._boxes = [[b.x, b.y, b.w, b.h] for b in (bboxes or [])]
        self._sel = None
        self._drag = None
        self._photo_key = None
        self._redraw()

    def set_boxes(self, bboxes, selected: int | None = None) -> None:
        """편집 결과 반영 (번호 재정렬 등). bboxes 는 x/y/w/h 속성을 가진 객체 목록."""
        self._boxes = [[b.x, b.y, b.w, b.h] for b in (bboxes or [])]
        self._sel = selected if selected is not None and 0 <= selected < len(self._boxes) else None
        self._draw_boxes()

    def set_editable(self, editable: bool) -> None:
        """처리 중에는 편집 차단."""
        self._editable = editable
        if not editable:
            self._drag = None

    # ------------------------------------------------------------------ v3.8 eyedropper

    def start_pick(self, on_color: Callable[[tuple[int, int, int] | None], None]) -> bool:
        """다음 클릭 한 번을 색 선택으로 쓴다. 취소(Esc)면 None 을 넘긴다. 이미지가 없으면 False."""
        if self._mode != "preview" or not self._editable:
            return False
        self._on_color = on_color
        self._drag = None
        self._canvas.configure(cursor="tcross")
        self._canvas.focus_set()
        self._redraw()
        return True

    def _finish_pick(self, color: tuple[int, int, int] | None) -> None:
        on_color, self._on_color = self._on_color, None
        if on_color is None:
            return
        self._canvas.configure(cursor="crosshair")
        self._redraw()
        on_color(color)

    def _color_at(self, sx: float, sy: float) -> tuple[int, int, int] | None:
        """화면 좌표의 원본 색. JPG 잡티를 피하려고 3x3 중앙값을 쓴다. 이미지 밖이면 None."""
        img = self._source_image
        ix = int((sx - self._ox) // self._scale)
        iy = int((sy - self._oy) // self._scale)
        if not (0 <= ix < img.width and 0 <= iy < img.height):
            return None
        area = img.crop(
            (max(0, ix - 1), max(0, iy - 1), min(img.width, ix + 2), min(img.height, iy + 2))
        ).convert("RGB")
        return tuple(sorted(ch.tobytes())[area.width * area.height // 2] for ch in area.split())

    # ------------------------------------------------------------------ events

    def _on_drop(self, event) -> None:
        raw = (event.data or "").strip()
        if not raw:
            return
        # tkinterdnd2 는 `{C:/a b.png} D:/c.png` 형태. Tcl 리스트 파서로 분해.
        self.dispatch_paths(list(self.tk.splitlist(raw)))

    def _open_picker(self) -> None:
        types = [
            (t("file_types"), "*.png *.jpg *.jpeg *.webp"),
            (t("all_files"), "*.*"),
        ]
        chosen = filedialog.askopenfilenames(title=t("picker_title"), filetypes=types)
        if chosen:
            self.dispatch_paths(list(chosen))

    def dispatch_paths(self, paths: list[str]) -> None:
        """파일/폴더 목록 입력. 이미지 1장이면 단일 흐름, 2장 이상이면 일괄 처리."""
        from tkinter import messagebox

        from src.core.pipeline import collect_image_paths

        try:
            images = collect_image_paths(paths)
        except Exception as e:
            logger.exception("collect_image_paths failed")
            messagebox.showerror(t("file_error_title"), t("file_error_msg", e=e))
            return
        if not images:
            messagebox.showerror(
                t("unsupported_title"),
                t("unsupported_msg"),
            )
            return
        if len(images) == 1 or self._on_files is None:
            self._on_file(str(images[0]))
        else:
            self._on_files(images)

    # ------------------------------------------------------------------ rendering

    def _on_resize(self, _event) -> None:
        self._redraw()

    def _redraw(self) -> None:
        c = self._canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w <= 2 or h <= 2:
            return

        if self._mode == "idle":
            self._draw_idle(w, h)
        elif self._mode == "preview" and self._source_image is not None:
            self._draw_preview(w, h)

    def _draw_idle(self, w: int, h: int) -> None:
        c = self._canvas
        # dashed border
        pad = 12
        c.create_rectangle(
            pad,
            pad,
            w - pad,
            h - pad,
            outline="#9aa0aa",
            dash=(6, 5),
            width=1,
        )
        cx, cy = w // 2, h // 2
        # icon (use a simple box-with-arrow ascii-ish glyph)
        c.create_text(
            cx,
            cy - 38,
            text="\U0001F5BC",
            font=_pick_font(40),
            fill="#7a7f88",
        )
        hint = (
            t("drop_hint")
            if _DND_AVAILABLE
            else t("click_hint")
        )
        c.create_text(
            cx,
            cy + 6,
            text=hint,
            font=_pick_font(13, "bold"),
            fill="#3a3f48",
        )
        if _DND_AVAILABLE:
            c.create_text(
                cx,
                cy + 30,
                text=t("or_click"),
                font=_pick_font(11),
                fill="#6b7079",
            )
        c.create_text(
            cx,
            cy + 56,
            text=t("formats_hint"),
            font=_pick_font(10),
            fill="#8a8f98",
        )

    def _draw_preview(self, w: int, h: int) -> None:
        if self._source_image is None:
            return
        img = self._source_image
        pad = 12
        bottom = 40  # 안내 문구 두 줄 자리
        avail_w = max(1, w - pad * 2)
        avail_h = max(1, h - pad * 2 - bottom)
        scale = min(avail_w / img.width, avail_h / img.height, 1.0)
        new_w = max(1, int(round(img.width * scale)))
        new_h = max(1, int(round(img.height * scale)))
        self._scale = scale
        self._ox = (w - new_w) // 2
        self._oy = pad + (avail_h - new_h) // 2

        key = (id(img), new_w, new_h)
        if self._photo_key != key:
            scaled = img.resize((new_w, new_h), Image.LANCZOS).convert("RGB")
            self._preview_photo = ImageTk.PhotoImage(scaled)
            self._photo_key = key
        c = self._canvas
        c.create_image(self._ox, self._oy, image=self._preview_photo, anchor="nw")
        c.create_text(
            w // 2,
            h - pad - 8,
            justify="center",
            text=t("pick_hint") if self._on_color else t("edit_hint"),
            font=_pick_font(9, "bold" if self._on_color else "normal"),
            fill=_BOX_SEL_COLOR if self._on_color else "#5a5f68",
        )
        self._draw_boxes()

    def _draw_boxes(self) -> None:
        c = self._canvas
        c.delete("box")
        if self._mode != "preview":
            return
        drag_idx = self._drag["idx"] if self._drag else None
        drag_box = self._drag.get("box") if self._drag else None
        doomed = self._touched(drag_box) if drag_box is not None and self._drag["part"] == "delete" else []
        for i, b in enumerate(self._boxes):
            if i == drag_idx and drag_box is not None:
                b = drag_box
            self._draw_one(i, b, selected=(i == self._sel), doomed=i in doomed)
        if self._drag and self._drag["part"] in ("new", "delete") and drag_box is not None:
            x1, y1, x2, y2 = self._to_screen(drag_box)
            color = _DELETE_COLOR if self._drag["part"] == "delete" else _BOX_SEL_COLOR
            c.create_rectangle(x1, y1, x2, y2, outline=color, width=2, dash=(6, 4), tags="box")

    def _draw_one(self, i: int, b, selected: bool, doomed: bool = False) -> None:
        c = self._canvas
        x1, y1, x2, y2 = self._to_screen(b)
        color = _DELETE_COLOR if doomed else _BOX_SEL_COLOR if selected else _BOX_COLOR
        c.create_rectangle(x1, y1, x2, y2, outline=color, width=3 if selected else 2, tags="box")
        tag = c.create_text(x1 + 4, y1 + 2, text=str(i + 1), anchor="nw",
                            font=_pick_font(9, "bold"), fill="white", tags="box")
        bx1, by1, bx2, by2 = c.bbox(tag)
        bg = c.create_rectangle(bx1 - 3, by1 - 1, bx2 + 3, by2 + 1, fill=color, outline=color, tags="box")
        c.tag_raise(tag, bg)
        if selected:
            for hx, hy in ((x1, y1), (x2, y1), (x1, y2), (x2, y2)):
                c.create_rectangle(hx - 4, hy - 4, hx + 4, hy + 4, fill="white", outline=color, tags="box")

    # ------------------------------------------------------------------ box editing

    def _to_screen(self, b) -> tuple[float, float, float, float]:
        x, y, w, h = b
        s = self._scale
        return (self._ox + x * s, self._oy + y * s, self._ox + (x + w) * s, self._oy + (y + h) * s)

    def _to_image(self, sx: float, sy: float) -> tuple[int, int]:
        img = self._source_image
        ix = int(round((sx - self._ox) / self._scale))
        iy = int(round((sy - self._oy) / self._scale))
        return max(0, min(img.width, ix)), max(0, min(img.height, iy))

    def _hit_test(self, sx: float, sy: float) -> tuple[int | None, str | None]:
        """화면 좌표 -> (영역 index, 부위). 선택된 영역을 우선, 그다음 위에 그려진 순서."""
        order = list(range(len(self._boxes) - 1, -1, -1))
        if self._sel is not None and self._sel in order:
            order.remove(self._sel)
            order.insert(0, self._sel)
        t = _HANDLE_PX
        for i in order:
            x1, y1, x2, y2 = self._to_screen(self._boxes[i])
            if not (x1 - t <= sx <= x2 + t and y1 - t <= sy <= y2 + t):
                continue
            part = ""
            if abs(sy - y1) <= t:
                part += "n"
            elif abs(sy - y2) <= t:
                part += "s"
            if abs(sx - x1) <= t:
                part += "w"
            elif abs(sx - x2) <= t:
                part += "e"
            if part:
                return i, part
            if x1 < sx < x2 and y1 < sy < y2:
                return i, "move"
        return None, None

    def _on_press(self, event) -> None:
        if self._mode != "preview":
            self._open_picker()
            return
        if not self._editable or self._source_image is None:
            return
        if self._on_color is not None:
            color = self._color_at(event.x, event.y)
            if color is not None:  # 이미지 밖 클릭은 무시하고 계속 대기
                self._finish_pick(color)
            return
        self._canvas.focus_set()
        idx, part = self._hit_test(event.x, event.y)
        start = self._to_image(event.x, event.y)
        if idx is not None:
            self._sel = idx
            self._drag = {"idx": idx, "part": part, "start": start, "orig": list(self._boxes[idx]), "box": None}
        else:
            self._sel = None
            self._drag = {"idx": None, "part": "new", "start": start, "orig": None, "box": None}
        self._draw_boxes()

    def _on_delete_press(self, event) -> None:
        """v3.11: 우클릭 드래그로 닿은 선택 영역을 삭제한다. 놓기 전까지 대상은 주황색으로 보인다."""
        if self._mode != "preview" or not self._editable or self._on_color is not None or self._drag is not None:
            return
        self._canvas.focus_set()
        self._drag = {
            "idx": None, "part": "delete", "start": self._to_image(event.x, event.y), "orig": None, "box": None
        }

    def _on_motion(self, event) -> None:
        d = self._drag
        if d is None:
            return
        img = self._source_image
        ix, iy = self._to_image(event.x, event.y)
        sx0, sy0 = d["start"]
        if d["part"] in ("new", "delete"):
            x1, x2 = sorted((sx0, ix))
            y1, y2 = sorted((sy0, iy))
            d["box"] = [x1, y1, x2 - x1, y2 - y1]
        elif d["part"] == "move":
            x, y, w, h = d["orig"]
            nx = max(0, min(img.width - w, x + ix - sx0))
            ny = max(0, min(img.height - h, y + iy - sy0))
            d["box"] = [nx, ny, w, h]
        else:
            x, y, w, h = d["orig"]
            x1, y1, x2, y2 = x, y, x + w, y + h
            if "w" in d["part"]:
                x1 = ix
            if "e" in d["part"]:
                x2 = ix
            if "n" in d["part"]:
                y1 = iy
            if "s" in d["part"]:
                y2 = iy
            x1, x2 = sorted((x1, x2))
            y1, y2 = sorted((y1, y2))
            d["box"] = [x1, y1, max(1, x2 - x1), max(1, y2 - y1)]
        self._draw_boxes()

    def _on_release(self, _event) -> None:
        d = self._drag
        self._drag = None
        if d is None or d["box"] is None:
            self._draw_boxes()
            return
        box = tuple(int(v) for v in d["box"])
        if d["part"] == "delete":
            # 클릭만 했거나 손이 살짝 떨린 것은 무시한다.
            touched = self._touched(box) if max(box[2], box[3]) * self._scale >= _MIN_NEW_BOX_PX else []
            self._draw_boxes()
            if touched:
                self._sel = None
                self._emit("delete", touched, None)
            return
        if d["part"] == "new":
            if box[2] * self._scale < _MIN_NEW_BOX_PX or box[3] * self._scale < _MIN_NEW_BOX_PX:
                self._draw_boxes()
                return
            self._boxes.append(list(box))
            self._sel = len(self._boxes) - 1
            self._draw_boxes()
            self._emit("add", None, box)
            return
        if list(box) == d["orig"]:
            self._draw_boxes()
            return
        self._boxes[d["idx"]] = list(box)
        self._draw_boxes()
        self._emit("change", d["idx"], box)

    def _touched(self, box) -> list[int]:
        """box 에 조금이라도 닿은 영역 index 목록."""
        x, y, w, h = box
        return [
            i for i, (bx, by, bw, bh) in enumerate(self._boxes)
            if x <= bx + bw and bx <= x + w and y <= by + bh and by <= y + h
        ]

    def _on_double(self, event) -> None:
        if self._mode != "preview" or not self._editable or self._on_color is not None:
            return
        idx, _ = self._hit_test(event.x, event.y)
        if idx is None:
            self._open_picker()

    def _on_hover(self, event) -> None:
        if self._mode != "preview" or self._drag is not None or self._on_color is not None:
            return
        _, part = self._hit_test(event.x, event.y)
        self._canvas.configure(cursor=_CURSORS.get(part, "crosshair"))

    def _on_delete_key(self, _event) -> None:
        if self._mode != "preview" or not self._editable or self._sel is None:
            return
        idx = self._sel
        self._sel = None
        self._emit("delete", [idx], None)

    def _emit(self, op: str, idx: int | list[int] | None, box) -> None:
        if self._on_box_edit is None:
            return
        try:
            self._on_box_edit(op, idx, box)
        except Exception:
            logger.exception(f"on_box_edit failed op={op} idx={idx}")


class StatusBar(ttk.Frame):
    """Bottom status bar: left status text + center progress bar + right object count."""

    def __init__(self, parent, **kw) -> None:
        super().__init__(parent, **kw)
        self.configure(padding=(12, 8))

        self._status_var = tk.StringVar(value=t("status_ready"))
        self._count_var = tk.StringVar(value="")

        self._status_label = ttk.Label(self, textvariable=self._status_var, anchor="w")
        self._status_label.grid(row=0, column=0, sticky="ew", padx=(0, 12))

        self._progress = ttk.Progressbar(
            self, mode="determinate", length=260, maximum=100
        )
        # progress is hidden by default; placed in grid only when active
        self._progress_visible = False

        self._count_label = ttk.Label(
            self, textvariable=self._count_var, anchor="e", foreground="#5a5f68"
        )
        self._count_label.grid(row=0, column=2, sticky="e")

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0)
        self.columnconfigure(2, weight=0)

    def set(self, text: str, progress: float | None = None) -> None:
        """Update status text, optionally show progress bar (0..1). None hides the bar."""
        self._status_var.set(text)
        if progress is None:
            if self._progress_visible:
                self._progress.grid_remove()
                self._progress_visible = False
        else:
            pct = max(0.0, min(1.0, float(progress))) * 100
            self._progress["value"] = pct
            if not self._progress_visible:
                self._progress.grid(row=0, column=1, sticky="ew", padx=(0, 12))
                self._progress_visible = True

    def set_object_count(self, n: int) -> None:
        if n <= 0:
            self._count_var.set("")
        else:
            self._count_var.set(t("object_count", n=n))
