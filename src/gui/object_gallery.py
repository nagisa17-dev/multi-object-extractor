# 검출된 객체 썸네일 + 체크박스 그리드를 표시하는 스크롤 가능 갤러리.
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from src.i18n import t
from src.utils.logger import get_logger

logger = get_logger(__name__)


_THUMB_SIZE = 180
_CELL_PAD = 10
_DEFAULT_COLS = 3
_GALLERY_BG = "#fafafa"  # sv_ttk light 창 배경과 같은 색


class ObjectGallery(ttk.Frame):
    """Scrollable grid of object thumbnails with per-item checkboxes."""

    def __init__(self, parent, **kw) -> None:
        super().__init__(parent, **kw)

        self._objects: list = []
        self._vars: list[tk.BooleanVar] = []
        self._photos: list[ImageTk.PhotoImage] = []  # GC guard
        self._cells: list[ttk.Frame] = []
        self._current_cols = _DEFAULT_COLS

        # canvas + scrollbar + inner frame pattern
        self._canvas = tk.Canvas(
            self,
            highlightthickness=0,
            background=_GALLERY_BG,
            bd=0,
        )
        self._scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self._canvas.yview
        )
        self._canvas.configure(yscrollcommand=self._scrollbar.set)

        self._scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._inner = ttk.Frame(self._canvas, padding=8)
        self._inner_window = self._canvas.create_window(
            (0, 0), window=self._inner, anchor="nw"
        )

        self._inner.bind("<Configure>", self._on_inner_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)

        # mouse wheel binding -- only when pointer is over gallery
        self._canvas.bind("<Enter>", self._bind_wheel)
        self._canvas.bind("<Leave>", self._unbind_wheel)

        self._empty_label: ttk.Label | None = None
        self._show_empty_state()

    # ------------------------------------------------------------------ public

    def set_objects(self, objects: list) -> None:
        """Replace gallery contents with a fresh list of ObjectResult."""
        self.clear()
        self._objects = list(objects or [])
        if not self._objects:
            self._show_empty_state()
            return

        for idx, obj in enumerate(self._objects):
            cell = self._build_cell(idx, obj)
            self._cells.append(cell)

        self._relayout()
        # reset scroll to top after repopulate
        self._canvas.yview_moveto(0.0)

    def get_selected_indices(self) -> list[int]:
        return [i for i, v in enumerate(self._vars) if v.get()]

    def select_all(self) -> None:
        for v in self._vars:
            v.set(True)

    def deselect_all(self) -> None:
        for v in self._vars:
            v.set(False)

    def clear(self) -> None:
        for child in list(self._inner.winfo_children()):
            child.destroy()
        self._objects = []
        self._vars = []
        self._photos = []
        self._cells = []
        self._empty_label = None

    # ------------------------------------------------------------------ build

    def _build_cell(self, idx: int, obj) -> ttk.Frame:
        cell = ttk.Frame(self._inner, padding=8, relief="solid", borderwidth=1)

        thumb_img = self._make_thumbnail(obj.thumbnail)
        photo = ImageTk.PhotoImage(thumb_img)
        self._photos.append(photo)

        thumb_label = ttk.Label(cell, image=photo, anchor="center")
        thumb_label.pack(pady=(4, 6))

        var = tk.BooleanVar(value=getattr(obj, "auto_selected", True))
        self._vars.append(var)

        # checkbox + filename on one row
        row = ttk.Frame(cell)
        row.pack(fill="x")
        chk = ttk.Checkbutton(row, variable=var)
        chk.pack(side="left")
        name_label = ttk.Label(
            row,
            text=str(obj.suggested_filename),
            anchor="w",
        )
        name_label.pack(side="left", fill="x", expand=True, padx=(4, 0))

        # warning row (if any)
        warning = getattr(obj, "warning", None)
        if warning:
            warn_label = ttk.Label(
                cell,
                text=f"⚠ {warning}",
                foreground="#a06a00",
                anchor="w",
                wraplength=_THUMB_SIZE + 16,
                justify="left",
            )
            warn_label.pack(fill="x", pady=(4, 0))

        # click on thumbnail toggles checkbox
        def _toggle(_e, v=var):
            v.set(not v.get())

        thumb_label.bind("<Button-1>", _toggle)
        return cell

    @staticmethod
    def _make_thumbnail(src: Image.Image) -> Image.Image:
        """Letterbox the source thumbnail into a _THUMB_SIZE square with white background."""
        if src is None:
            return Image.new("RGB", (_THUMB_SIZE, _THUMB_SIZE), (255, 255, 255))
        w, h = src.size
        if w <= 0 or h <= 0:
            return Image.new("RGB", (_THUMB_SIZE, _THUMB_SIZE), (255, 255, 255))
        scale = min(_THUMB_SIZE / w, _THUMB_SIZE / h)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = src.resize((new_w, new_h), Image.LANCZOS)
        canvas = Image.new("RGB", (_THUMB_SIZE, _THUMB_SIZE), (255, 255, 255))
        x = (_THUMB_SIZE - new_w) // 2
        y = (_THUMB_SIZE - new_h) // 2
        if resized.mode == "RGBA":
            canvas.paste(resized, (x, y), mask=resized.split()[3])
        else:
            canvas.paste(resized.convert("RGB"), (x, y))
        return canvas

    # ------------------------------------------------------------------ layout

    def _show_empty_state(self) -> None:
        if self._empty_label is not None:
            return
        self._empty_label = ttk.Label(
            self._inner,
            text=t("gallery_empty"),
            foreground="#7a7f88",
            padding=24,
        )
        self._empty_label.grid(row=0, column=0, sticky="nsew")

    def _relayout(self) -> None:
        # forget any prior grid placement
        for cell in self._cells:
            cell.grid_forget()
        if self._empty_label is not None:
            self._empty_label.destroy()
            self._empty_label = None

        cols = max(1, self._current_cols)
        # configure column weights so cells distribute evenly
        for col in range(cols):
            self._inner.columnconfigure(col, weight=1, uniform="gallery")

        for idx, cell in enumerate(self._cells):
            r, c = divmod(idx, cols)
            cell.grid(row=r, column=c, padx=_CELL_PAD, pady=_CELL_PAD, sticky="nsew")

    def _compute_cols(self, canvas_w: int) -> int:
        if canvas_w <= 0:
            return _DEFAULT_COLS
        # cell width = thumb + paddings + borders, roughly
        cell_w = _THUMB_SIZE + 2 * (_CELL_PAD + 12)
        cols = max(1, canvas_w // cell_w)
        return min(cols, 4)

    # ------------------------------------------------------------------ events

    def _on_inner_configure(self, _event) -> None:
        self._update_scrollregion()

    def _update_scrollregion(self) -> None:
        # v3.10: 내용이 화면보다 짧으면 범위를 화면 높이에 맞춰 스크롤되지 않게 한다.
        height = max(self._inner.winfo_reqheight(), self._canvas.winfo_height())
        self._canvas.configure(scrollregion=(0, 0, self._canvas.winfo_width(), height))

    def _on_canvas_configure(self, event) -> None:
        # keep inner frame matching canvas width
        self._canvas.itemconfigure(self._inner_window, width=event.width)
        new_cols = self._compute_cols(event.width)
        if new_cols != self._current_cols and self._cells:
            self._current_cols = new_cols
            self._relayout()
        else:
            self._current_cols = new_cols
        self._update_scrollregion()

    def _bind_wheel(self, _event) -> None:
        # Windows/macOS use MouseWheel, Linux uses Button-4/5
        self._canvas.bind_all("<MouseWheel>", self._on_wheel)
        self._canvas.bind_all("<Button-4>", self._on_wheel_linux)
        self._canvas.bind_all("<Button-5>", self._on_wheel_linux)

    def _unbind_wheel(self, _event) -> None:
        self._canvas.unbind_all("<MouseWheel>")
        self._canvas.unbind_all("<Button-4>")
        self._canvas.unbind_all("<Button-5>")

    def _on_wheel(self, event) -> None:
        # event.delta is +/- 120 on Windows; normalize to lines
        step = -1 if event.delta > 0 else 1
        self._canvas.yview_scroll(step, "units")

    def _on_wheel_linux(self, event) -> None:
        step = -1 if event.num == 4 else 1
        self._canvas.yview_scroll(step, "units")
