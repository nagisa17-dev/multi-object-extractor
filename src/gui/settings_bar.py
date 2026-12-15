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
from src.i18n import t
from src.utils.color import parse_hex, to_hex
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
        on_pick: Callable[[str], None],
        initial: UserSettings | None = None,
        **kw,
    ) -> None:
        super().__init__(parent, **kw)
        self._on_apply = on_apply
        self._on_pick = on_pick  # v3.8: 스포이드 클릭. 인자는 'source_bg' / 'output_bg'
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
        ttk.Label(self, text=t("size"), font=font_label).grid(row=0, column=col, padx=(0, 6))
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
        ttk.Label(self, text=t("ratio"), font=font_label).grid(row=0, column=col, padx=(0, 6))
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
        ttk.Label(self, text=t("merge"), font=font_label).grid(row=0, column=col, padx=(0, 6))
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
        ttk.Label(self, text=t("split"), font=font_label).grid(row=0, column=col, padx=(0, 6))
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
        self.btn_apply = ttk.Button(self, text=t("apply"), command=self._handle_apply)
        self.btn_apply.grid(row=0, column=col, padx=(0, 0))

        # v3.8: 둘째 줄 - 원본 배경색 / 결과 배경색 (색 견본 + 코드 입력 + 스포이드)
        colors = ttk.Frame(self)
        colors.grid(row=1, column=0, columnspan=col + 1, sticky="e", pady=(8, 0))
        self.color_vars: dict[str, tk.StringVar] = {}
        self._swatches: dict[str, tk.Label] = {}
        self._color_widgets: dict[str, list[ttk.Widget]] = {}
        for i, key in enumerate(("source_bg", "output_bg")):
            var = tk.StringVar(value="#FFFFFF")
            ttk.Label(colors, text=t(key), font=font_label).grid(
                row=0, column=i * 4, padx=(0 if i == 0 else 20, 6)
            )
            swatch = tk.Label(colors, width=3, background="#FFFFFF", relief="solid", borderwidth=1)
            swatch.grid(row=0, column=i * 4 + 1, padx=(0, 4))
            entry = ttk.Entry(colors, textvariable=var, width=9)
            entry.grid(row=0, column=i * 4 + 2, padx=(0, 4))
            entry.bind("<Return>", lambda _e: self._handle_apply())
            btn = ttk.Button(colors, text=t("eyedropper"), command=lambda k=key: self._on_pick(k))
            btn.grid(row=0, column=i * 4 + 3)
            self.color_vars[key] = var
            self._swatches[key] = swatch
            self._color_widgets[key] = [entry, btn]
            var.trace_add("write", lambda *_a, k=key: self._update_swatch(k))

        # v3.9: 켜면 원본 배경을 그대로 두므로 결과 배경 입력은 잠근다.
        self.keep_bg_var = tk.BooleanVar(value=False)
        self.chk_keep_bg = ttk.Checkbutton(
            colors, text=t("keep_background"), variable=self.keep_bg_var, command=self._sync_output_bg_state
        )
        self.chk_keep_bg.grid(row=0, column=8, padx=(12, 0))

    def _sync_output_bg_state(self, enabled: bool = True) -> None:
        state = "normal" if enabled and not self.keep_bg_var.get() else "disabled"
        for w in self._color_widgets["output_bg"]:
            w.configure(state=state)

    def _update_swatch(self, key: str) -> None:
        """입력 중인 코드가 올바를 때만 견본 색을 바꾼다."""
        try:
            color = to_hex(parse_hex(self.color_vars[key].get()))
        except ValueError:
            return
        self._swatches[key].configure(background=color)

    # ------------------------------------------------------------------ events

    def _handle_apply(self) -> None:
        if str(self.btn_apply.cget("state")) == "disabled":  # 처리 중 Enter
            return
        try:
            settings = self.get_settings()
        except ValueError as e:
            from tkinter import messagebox

            messagebox.showerror(t("input_error"), str(e))
            return
        self._on_apply(settings)

    # ------------------------------------------------------------------ public

    def get_settings(self) -> UserSettings:
        """현재 UI 값으로 UserSettings 구성. 유효성 검사 포함."""
        w = self._parse_dim(self.w_var.get(), t("width"))
        h = self._parse_dim(self.h_var.get(), t("height"))

        ratio_text = self.ratio_var.get().strip().rstrip("%")
        try:
            fill = float(ratio_text) / 100.0
        except ValueError:
            raise ValueError(t("err_ratio", v=self.ratio_var.get()))

        close_k = self._parse_int_range(self.close_var.get(), t("merge"), CLOSE_KERNEL_MIN, CLOSE_KERNEL_MAX)
        split_k = self._parse_int_range(self.split_var.get(), t("split"), SPLIT_KERNEL_MIN, SPLIT_KERNEL_MAX)

        s = UserSettings(
            canvas_w=w,
            canvas_h=h,
            fill_ratio=fill,
            close_kernel=close_k,
            split_kernel=split_k,
            source_bg=self._parse_color("source_bg"),
            output_bg=self._parse_color("output_bg"),
            keep_background=self.keep_bg_var.get(),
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
        self.set_color("source_bg", s.source_bg)
        self.set_color("output_bg", s.output_bg)
        self.keep_bg_var.set(s.keep_background)
        self._sync_output_bg_state()

    def set_color(self, key: str, color: str) -> None:
        self.color_vars[key].set(color)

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
        for w in self._color_widgets["source_bg"]:
            w.configure(state=state_norm)
        self.chk_keep_bg.configure(state=state_norm)
        self._sync_output_bg_state(enabled)

    # ------------------------------------------------------------------ helpers

    def _parse_color(self, key: str) -> str:
        text = self.color_vars[key].get()
        try:
            return to_hex(parse_hex(text))
        except ValueError:
            raise ValueError(t("err_color", label=t(key), text=text))

    @staticmethod
    def _parse_int_range(text: str, label: str, lo: int, hi: int) -> int:
        """v3.6: 직접 입력 값 검증. 정수 + 범위 밖이면 범위를 알려 주는 오류."""
        try:
            v = int(text.strip())
        except ValueError:
            raise ValueError(t("err_int_range", label=label, lo=lo, hi=hi, text=text))
        if not lo <= v <= hi:
            raise ValueError(t("err_range", label=label, lo=lo, hi=hi, v=v))
        return v

    @staticmethod
    def _parse_dim(text: str, label: str) -> int:
        text = text.strip()
        if not text:
            raise ValueError(t("err_dim_empty", label=label))
        try:
            v = int(text)
        except ValueError:
            raise ValueError(t("err_dim_int", label=label, text=text))
        if v < CANVAS_SIZE_MIN or v > CANVAS_SIZE_MAX:
            raise ValueError(t("err_dim_range", label=label, lo=CANVAS_SIZE_MIN, hi=CANVAS_SIZE_MAX))
        return v
