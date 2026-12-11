# 원본 이미지 + 빨간 bbox overlay 를 표시하는 미리보기 위젯.
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from src.utils.logger import get_logger

logger = get_logger(__name__)


class SourcePreview(ttk.Frame):
    """Standalone source-image preview with red bbox overlay.

    Note: in the current layout DropZone handles both idle and preview states,
    so this widget is a thin alternative for cases where only preview is needed.
    """

    def __init__(self, parent, **kw) -> None:
        super().__init__(parent, **kw)
        self.configure(padding=4)

        self._source_image: Image.Image | None = None
        self._bboxes: list = []
        self._photo: ImageTk.PhotoImage | None = None

        self._canvas = tk.Canvas(
            self,
            highlightthickness=1,
            highlightbackground="#bcbcc4",
            background="#fafafb",
            bd=0,
        )
        self._canvas.pack(fill="both", expand=True)
        self._canvas.bind("<Configure>", lambda _e: self._redraw())

    def set_image(self, source_image: Image.Image, bboxes=None) -> None:
        self._source_image = source_image
        self._bboxes = list(bboxes or [])
        self._redraw()

    def clear(self) -> None:
        self._source_image = None
        self._bboxes = []
        self._photo = None
        self._canvas.delete("all")

    def _redraw(self) -> None:
        c = self._canvas
        c.delete("all")
        if self._source_image is None:
            return

        w = c.winfo_width()
        h = c.winfo_height()
        if w <= 2 or h <= 2:
            return

        img = self._source_image
        pad = 8
        avail_w = max(1, w - pad * 2)
        avail_h = max(1, h - pad * 2)
        scale = min(avail_w / img.width, avail_h / img.height, 1.0)
        new_w = max(1, int(round(img.width * scale)))
        new_h = max(1, int(round(img.height * scale)))

        scaled = img.resize((new_w, new_h), Image.LANCZOS).convert("RGB")
        if self._bboxes:
            draw = ImageDraw.Draw(scaled)
            for bb in self._bboxes:
                x1 = int(round(bb.x * scale))
                y1 = int(round(bb.y * scale))
                x2 = int(round((bb.x + bb.w) * scale))
                y2 = int(round((bb.y + bb.h) * scale))
                draw.rectangle([x1, y1, x2, y2], outline=(220, 30, 30), width=3)

        self._photo = ImageTk.PhotoImage(scaled)
        c.create_image(w // 2, h // 2, image=self._photo, anchor="center")
