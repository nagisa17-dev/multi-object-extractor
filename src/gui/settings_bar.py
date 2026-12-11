# 헤더 우측에 인라인으로 배치되는 컴팩트 설정 바.
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.constants import (
    CANVAS_SIZE_MAX,
    CANVAS_SIZE_MIN,
    CANVAS_SIZE_PRESETS,
    CLOSE_KERNEL_MAX,
    CLOSE_KERNEL_MIN,
    FILL_RATIO_CHOICES,
    SPLIT_KERNEL_MAX,
    SPLIT_KERNEL_MIN,
)
from src.gui.components import _pick_font
from src.utils.logger import get_logger
from src.utils.settings import UserSettings

logger = get_logger(__name__)


def _block_wheel(widget) -> None:
    """마우스 휠로 콤보 값이 바뀌지 않게 막는다 (스크롤 중 오조작 방지)."""
    widget.bind("<MouseWheel>", lambda _e: "break")
    widget.bind("<Button-4>", lambda _e: "break")
    widget.bind("<Button-5>", lambda _e: "break")


class SettingsBar(ttk.Frame):
    """헤더 우측 인라인 설정 바. 출력 W x H + 비율 콤보 + 객체 사이 구분 콤보 + 적용 버튼."""

    def __init__(
        self,
        parent,
        *,
        on_apply: Callable[[UserSettings], None],
        initial: UserSettings | None = None,
        **kw,
    ) -> None:
        super().__init__(parent, **kw)
        self._on_apply = on_apply
        self._build()
        if initial is not None:
            self.set_settings(initial)

    # ------------------------------------------------------------------ build

    def _build(self) -> None:
        font_label = _pick_font(10, "bold")
        preset_w_values = [str(v) for v in CANVAS_SIZE_PRESETS]
        ratio_values = [f"{int(round(r * 100))}%" for r in FILL_RATIO_CHOICES]
        close_values = [str(i) for i in range(CLOSE_KERNEL_MIN, CLOSE_KERNEL_MAX + 1)]
        split_values = [str(i) for i in range(SPLIT_KERNEL_MIN, SPLIT_KERNEL_MAX + 1)]

        col = 0

        # 출력 W x H
        ttk.Label(self, text="출력", font=font_label).grid(row=0, column=col, padx=(0, 6))
        col += 1

        self.w_var = tk.StringVar(value=str(1000))
        self.w_combo = ttk.Combobox(
            self,
            textvariable=self.w_var,
            values=preset_w_values,
            state="normal",
            width=6,
        )
        self.w_combo.grid(row=0, column=col, padx=(0, 2))
        col += 1

        ttk.Label(self, text="x", font=font_label).grid(row=0, column=col, padx=(2, 2))
        col += 1

        self.h_var = tk.StringVar(value=str(1000))
        self.h_combo = ttk.Combobox(
            self,
            textvariable=self.h_var,
            values=preset_w_values,
            state="normal",
            width=6,
        )
        self.h_combo.grid(row=0, column=col, padx=(0, 16))
        col += 1

        # 비율
        ttk.Label(self, text="비율", font=font_label).grid(row=0, column=col, padx=(0, 6))
        col += 1

        self.ratio_var = tk.StringVar(value="80%")
        self.ratio_combo = ttk.Combobox(
            self,
            textvariable=self.ratio_var,
            values=ratio_values,
            state="readonly",
            width=6,
        )
        self.ratio_combo.grid(row=0, column=col, padx=(0, 16))
        col += 1

        # 객체 사이 구분
        ttk.Label(self, text="구분", font=font_label).grid(row=0, column=col, padx=(0, 6))
        col += 1

        self.close_var = tk.StringVar(value="5")
        self.close_combo = ttk.Combobox(
            self,
            textvariable=self.close_var,
            values=close_values,
            state="normal",   # v3.6: 목록 선택 + 숫자 직접 입력
            width=4,
        )
        self.close_combo.grid(row=0, column=col, padx=(0, 16))
        _block_wheel(self.close_combo)
        col += 1

        # v3.5: 가는 연결부 분리 (0 = 끔)
        ttk.Label(self, text="분리", font=font_label).grid(row=0, column=col, padx=(0, 6))
        col += 1

        self.split_var = tk.StringVar(value="5")
        self.split_combo = ttk.Combobox(
            self,
            textvariable=self.split_var,
            values=split_values,
            state="normal",   # v3.6: 목록 선택 + 숫자 직접 입력
            width=4,
        )
        self.split_combo.grid(row=0, column=col, padx=(0, 16))
        _block_wheel(self.split_combo)
        col += 1

        # 적용
        self.btn_apply = ttk.Button(self, text="적용", command=self._handle_apply)
        self.btn_apply.grid(row=0, column=col, padx=(0, 0))

    # ------------------------------------------------------------------ events

    def _handle_apply(self) -> None:
        try:
            settings = self.get_settings()
        except ValueError as e:
            from tkinter import messagebox

            messagebox.showerror("입력 오류", str(e))
            return
        self._on_apply(settings)

    # ------------------------------------------------------------------ public

    def get_settings(self) -> UserSettings:
        """현재 UI 값으로 UserSettings 구성. 유효성 검사 포함."""
        w = self._parse_dim(self.w_var.get(), "가로")
        h = self._parse_dim(self.h_var.get(), "세로")

        ratio_text = self.ratio_var.get().strip().rstrip("%")
        try:
            fill = float(ratio_text) / 100.0
        except ValueError:
            raise ValueError(f"채우기 비율 형식이 잘못되었습니다. {self.ratio_var.get()!r}")

        close_k = self._parse_int_range(self.close_var.get(), "구분", CLOSE_KERNEL_MIN, CLOSE_KERNEL_MAX)
        split_k = self._parse_int_range(self.split_var.get(), "분리", SPLIT_KERNEL_MIN, SPLIT_KERNEL_MAX)

        s = UserSettings(
            canvas_w=w,
            canvas_h=h,
            fill_ratio=fill,
            close_kernel=close_k,
            split_kernel=split_k,
        ).clamp()
        return s

    def set_settings(self, settings: UserSettings) -> None:
        """UserSettings -> UI 값 반영. last_output_dir 은 사이드바 책임 아님."""
        s = UserSettings(**vars(settings)).clamp()
        self.w_var.set(str(s.canvas_w))
        self.h_var.set(str(s.canvas_h))
        pct = int(round(s.fill_ratio * 100))
        self.ratio_var.set(f"{pct}%")
        self.close_var.set(str(s.close_kernel))
        self.split_var.set(str(s.split_kernel))

    def set_enabled(self, enabled: bool) -> None:
        """처리 중에는 변경 차단."""
        state_norm = "normal" if enabled else "disabled"
        state_ro = "readonly" if enabled else "disabled"
        self.w_combo.configure(state=state_norm)
        self.h_combo.configure(state=state_norm)
        self.ratio_combo.configure(state=state_ro)
        self.close_combo.configure(state=state_norm)
        self.split_combo.configure(state=state_norm)
        self.btn_apply.configure(state=state_norm)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _parse_int_range(text: str, label: str, lo: int, hi: int) -> int:
        """v3.6: 직접 입력 값 검증. 정수 + 범위 밖이면 범위를 알려 주는 오류."""
        try:
            v = int(text.strip())
        except ValueError:
            raise ValueError(f"{label} 값은 {lo}~{hi} 사이 정수로 입력하세요. 입력값 {text!r}")
        if not lo <= v <= hi:
            raise ValueError(f"{label} 값은 {lo}~{hi} 사이로 입력하세요. 입력값 {v}")
        return v

    @staticmethod
    def _parse_dim(text: str, label: str) -> int:
        text = text.strip()
        if not text:
            raise ValueError(f"{label} 사이즈를 입력해 주세요.")
        try:
            v = int(text)
        except ValueError:
            raise ValueError(f"{label} 사이즈는 정수여야 합니다. (입력값. {text})")
        if v < CANVAS_SIZE_MIN or v > CANVAS_SIZE_MAX:
            raise ValueError(
                f"{label} 사이즈는 {CANVAS_SIZE_MIN}~{CANVAS_SIZE_MAX} 범위여야 합니다."
            )
        return v
