# 메인 윈도우 레이아웃, 워커 스레드, 이벤트 핸들러 모음.
from __future__ import annotations

import os
import queue
import sys
import tempfile
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import ImageGrab

from src.constants import APP_NAME, APP_VERSION
from src.gui.components import DropZone, StatusBar, _pick_font
from src.gui.object_gallery import ObjectGallery
from src.gui.settings_bar import SettingsBar, _block_wheel
from src.i18n import LANGUAGE_NAMES, LANGUAGES, set_language, t
from src.utils.color import parse_hex, to_hex
from src.utils.config import DEFAULT_OUTPUT_DIR, ensure_dir, get_resource_path
from src.utils.logger import get_logger
from src.utils.settings import UserSettings, load_settings, save_settings

logger = get_logger(__name__)


_WINDOW_W = 1440
_WINDOW_H = 860
_MIN_W = 1240
_MIN_H = 760


class MainWindow:
    """Single-window UI: header + (drop/preview | gallery) + status/actions."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue = queue.Queue()
        self.current_result = None  # ExtractionResult | None
        self._current_source_path: str | None = None  # 적용 버튼 재검출용
        self._processing = False

        # v3: 사용자 설정 로드 (없으면 기본값).
        self._settings: UserSettings = load_settings()
        set_language(self._settings.language)
        logger.info(
            f"loaded user settings canvas={self._settings.canvas_w}x{self._settings.canvas_h} "
            f"fill={self._settings.fill_ratio} close_k={self._settings.close_kernel} "
            f"split_k={self._settings.split_kernel} "
            f"last_out={self._settings.last_output_dir!r}"
        )

        # v3.1: 최근 사용한 저장 폴더 복원. 빈 값이면 기본 위치.
        self._output_dir: Path = self._resolve_initial_output_dir()

        self._configure_root()
        self._build_ui()

        # v3.4: Ctrl+V 로 클립보드 이미지/파일 붙여넣기.
        self.root.bind("<Control-v>", self._on_paste)
        self.root.bind("<Control-V>", self._on_paste)

        self.root.after(50, self._poll_queue)

    def _resolve_initial_output_dir(self) -> Path:
        """저장된 last_output_dir 이 있으면 그 경로, 없거나 빈 값이면 DEFAULT_OUTPUT_DIR."""
        raw = (self._settings.last_output_dir or "").strip()
        if raw:
            return Path(raw)
        return Path(DEFAULT_OUTPUT_DIR)

    def _configure_styles(self) -> None:
        """v3.2. '실행' 버튼을 시각적으로 크게. 기존 Accent.TButton 위에 폰트/패딩 키운 style."""
        style = ttk.Style()
        try:
            style.configure(
                "BigAccent.TButton",
                font=_pick_font(12, "bold"),
                padding=(18, 10),
            )
        except tk.TclError:
            logger.debug("BigAccent.TButton style configure failed", exc_info=True)

    # ------------------------------------------------------------------ setup

    def _configure_root(self) -> None:
        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.geometry(f"{_WINDOW_W}x{_WINDOW_H}")
        self.root.minsize(_MIN_W, _MIN_H)
        self._center_window(_WINDOW_W, _WINDOW_H)

        # icon (best-effort; ico may not exist yet)
        try:
            ico_path = get_resource_path("assets/logo_mark.ico")
            if ico_path.exists():
                self.root.iconbitmap(str(ico_path))
        except Exception:
            logger.debug("window icon not set", exc_info=True)

    def _center_window(self, w: int, h: int) -> None:
        try:
            self.root.update_idletasks()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2)
            self.root.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            logger.debug("center_window failed", exc_info=True)

    def _build_ui(self) -> None:
        root = self.root

        # root grid: header (row0), body (row1, expand), actions (row2), statusbar (row3)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        # custom styles
        self._configure_styles()

        # ---------------- header (title block + inline settings bar right)
        header = ttk.Frame(root, padding=(24, 18, 24, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)  # title block grows
        header.columnconfigure(1, weight=0)  # settings bar hugs right

        title_block = ttk.Frame(header)
        title_block.grid(row=0, column=0, sticky="w")

        title = ttk.Label(
            title_block,
            text=APP_NAME,
            font=_pick_font(22, "bold"),
        )
        title.grid(row=0, column=0, sticky="w")
        subtitle = ttk.Label(
            title_block,
            text=t("app_subtitle"),
            foreground="#5a5f68",
            font=_pick_font(11),
        )
        subtitle.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.settings_bar = SettingsBar(
            header,
            on_apply=self._on_settings_apply,
            on_pick=self._on_pick_color,
            initial=self._settings,
        )
        self.settings_bar.grid(row=0, column=1, rowspan=2, sticky="e")

        # v3.7: 화면 언어 전환 (한국어 / English)
        self.lang_var = tk.StringVar(value=LANGUAGE_NAMES[self._settings.language])
        self.lang_combo = ttk.Combobox(
            header,
            textvariable=self.lang_var,
            values=[LANGUAGE_NAMES[c] for c in LANGUAGES],
            state="readonly",
            width=8,
        )
        self.lang_combo.grid(row=0, column=2, rowspan=2, sticky="e", padx=(16, 0))
        self.lang_combo.bind("<<ComboboxSelected>>", self._on_language_selected)
        _block_wheel(self.lang_combo)

        # ---------------- body (2 cols: drop/preview | gallery)
        body = ttk.Frame(root, padding=(20, 8, 20, 8))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=45, uniform="body")
        body.columnconfigure(1, weight=55, uniform="body")
        body.rowconfigure(0, weight=1)

        # left: drop / preview
        left = ttk.Frame(body, padding=(0, 0, 10, 0))
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        left_header = ttk.Label(
            left, text=t("source_image"), font=_pick_font(12, "bold")
        )
        left_header.grid(row=0, column=0, sticky="w", pady=(0, 6))

        self.drop_zone = DropZone(
            left,
            on_file=self._on_file_selected,
            on_files=self._on_files_selected,
            on_box_edit=self._on_box_edit,
        )
        self.drop_zone.grid(row=1, column=0, sticky="nsew")

        # right: gallery + controls
        right = ttk.Frame(body, padding=(10, 0, 0, 0))
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        right_header = ttk.Label(
            right, text=t("detected_objects"), font=_pick_font(12, "bold")
        )
        right_header.grid(row=0, column=0, sticky="w", pady=(0, 6))

        self.gallery = ObjectGallery(right)
        self.gallery.grid(row=1, column=0, sticky="nsew")

        # gallery controls (select all / deselect / format)
        gctl = ttk.Frame(right, padding=(0, 10, 0, 0))
        gctl.grid(row=2, column=0, sticky="ew")
        gctl.columnconfigure(2, weight=1)

        self.btn_select_all = ttk.Button(
            gctl, text=t("select_all"), command=self._on_select_all
        )
        self.btn_select_all.grid(row=0, column=0, padx=(0, 6))

        self.btn_deselect_all = ttk.Button(
            gctl, text=t("deselect_all"), command=self._on_deselect_all
        )
        self.btn_deselect_all.grid(row=0, column=1, padx=(0, 6))

        ttk.Label(gctl, text="").grid(row=0, column=2)  # spacer

        ttk.Label(gctl, text=t("format")).grid(row=0, column=3, padx=(0, 6))
        self.format_var = tk.StringVar(value="PNG")
        self.format_combo = ttk.Combobox(
            gctl,
            textvariable=self.format_var,
            values=["PNG", "JPG"],
            state="readonly",
            width=6,
        )
        self.format_combo.grid(row=0, column=4)

        # ---------------- bottom action row (path + pick / open / run)
        actions = ttk.Frame(root, padding=(20, 8, 20, 6))
        actions.grid(row=2, column=0, sticky="ew")
        actions.columnconfigure(1, weight=1)

        ttk.Label(
            actions, text=t("save_to"), font=_pick_font(10, "bold")
        ).grid(row=0, column=0, padx=(0, 8))

        self.path_var = tk.StringVar(value=str(self._output_dir))
        self.path_label = ttk.Label(
            actions,
            textvariable=self.path_var,
            foreground="#5a5f68",
            anchor="w",
        )
        self.path_label.grid(row=0, column=1, sticky="ew", padx=(0, 12))

        self.subfolder_var = tk.BooleanVar(value=self._settings.use_subfolder)
        self.chk_subfolder = ttk.Checkbutton(
            actions,
            text=t("subfolder"),
            variable=self.subfolder_var,
            command=self._on_subfolder_toggled,
        )
        self.chk_subfolder.grid(row=0, column=2, padx=(0, 12))

        self.btn_pick_dir = ttk.Button(
            actions,
            text=t("pick_dir"),
            command=self._on_pick_output_dir,
        )
        self.btn_pick_dir.grid(row=0, column=3, padx=(0, 8))

        self.btn_open_dir = ttk.Button(
            actions,
            text=t("open_dir"),
            command=self._on_open_output_dir,
        )
        self.btn_open_dir.grid(row=0, column=4, padx=(0, 8))

        self.btn_run = ttk.Button(
            actions,
            text=t("run"),
            style="BigAccent.TButton",
            command=self._on_run,
            width=14,
        )
        self.btn_run.grid(row=0, column=5, ipady=2)

        # ---------------- status bar
        self.status_bar = StatusBar(root)
        self.status_bar.grid(row=3, column=0, sticky="ew")

        # initial state
        self._set_controls_enabled(False)

    # ------------------------------------------------------------------ state

    def _set_controls_enabled(self, has_result: bool) -> None:
        state = "normal" if has_result else "disabled"
        self.btn_select_all.configure(state=state)
        self.btn_deselect_all.configure(state=state)
        self.btn_run.configure(state=state)
        # folder pick / open / format combo are always available
        self.format_combo.configure(state="readonly")
        self.btn_open_dir.configure(state="normal")
        self.btn_pick_dir.configure(state="normal")
        self.chk_subfolder.configure(state="normal")

    def _set_processing_state(self, on: bool) -> None:
        self._processing = on
        if hasattr(self, "drop_zone"):
            self.drop_zone.set_editable(not on)
        cursor = "watch" if on else ""
        try:
            self.root.configure(cursor=cursor)
        except tk.TclError:
            logger.debug("cursor configure failed", exc_info=True)
        if on:
            # disable user controls during processing
            self.btn_select_all.configure(state="disabled")
            self.btn_deselect_all.configure(state="disabled")
            self.btn_run.configure(state="disabled")
            self.btn_pick_dir.configure(state="disabled")
            self.chk_subfolder.configure(state="disabled")
            self.format_combo.configure(state="disabled")
            if hasattr(self, "settings_bar"):
                self.settings_bar.set_enabled(False)
            self.lang_combo.configure(state="disabled")
        else:
            has_result = self.current_result is not None
            self._set_controls_enabled(has_result)
            self.format_combo.configure(state="readonly")
            if hasattr(self, "settings_bar"):
                self.settings_bar.set_enabled(True)
            self.lang_combo.configure(state="readonly")

    # ------------------------------------------------------------------ events

    def _on_file_selected(self, path: str, follow_source_dir: bool = True) -> None:
        if self._processing:
            messagebox.showinfo(t("busy_title"), t("busy_msg"))
            return
        logger.info(f"file selected: {path}")
        self._current_source_path = path
        # 입력 이미지 폴더를 기본 저장 위치로. 이후 '저장 위치' 버튼으로 변경 가능.
        # 클립보드 이미지(임시 파일)는 저장 위치를 바꾸지 않는다.
        if follow_source_dir:
            self._set_output_dir(Path(path).parent)
        self.current_result = None
        self.gallery.clear()
        self.drop_zone.show_idle()
        self.status_bar.set(t("status_analyzing"), 0.0)
        self.status_bar.set_object_count(0)
        self._set_processing_state(True)
        threading.Thread(
            target=self._worker_process,
            args=(path, self._settings),
            daemon=True,
        ).start()

    def _on_files_selected(self, paths: list[Path]) -> None:
        """v3.4: 이미지 여러 장 / 폴더 입력. 검출된 객체 전부를 각 원본 폴더에 자동 저장."""
        if self._processing:
            messagebox.showinfo(t("busy_title"), t("busy_msg"))
            return
        fmt = self.format_var.get() or "PNG"
        where = t("batch_where_sub") if self.subfolder_var.get() else t("batch_where")
        if not messagebox.askokcancel(
            t("batch_title"),
            t("batch_confirm", n=len(paths), fmt=fmt, where=where),
        ):
            return
        logger.info(f"batch selected: {len(paths)} files")
        self._current_source_path = None
        self._set_output_dir(paths[0].parent)
        self.current_result = None
        self.gallery.clear()
        self.drop_zone.show_idle()
        self.status_bar.set_object_count(0)
        self.status_bar.set(t("status_batch", n=len(paths)), 0.0)
        self._set_processing_state(True)
        threading.Thread(
            target=self._worker_batch,
            args=(paths, self._settings, fmt, self.subfolder_var.get()),
            daemon=True,
        ).start()

    def _worker_batch(
        self, paths: list[Path], settings: UserSettings, fmt: str, use_subfolder: bool
    ) -> None:
        try:
            from src.core.pipeline import process_batch

            def cb(msg: str, ratio: float) -> None:
                self.queue.put(("progress", msg, ratio))

            result = process_batch(
                paths,
                canvas_w=settings.canvas_w,
                canvas_h=settings.canvas_h,
                fill_ratio=settings.fill_ratio,
                close_kernel=settings.close_kernel,
                split_kernel=settings.split_kernel,
                source_bg=parse_hex(settings.source_bg),
                output_bg=parse_hex(settings.output_bg),
                keep_background=settings.keep_background,
                format=fmt,
                use_subfolder=use_subfolder,
                progress_cb=cb,
            )
            self.queue.put(("batch_done", result))
        except Exception as e:
            logger.exception("worker_batch failed")
            self.queue.put(("save_error", str(e)))

    def _on_batch_done(self, result) -> None:
        self._set_processing_state(False)
        total = result.processed + len(result.failed)
        msg = t("batch_result", ok=result.processed, total=total, saved=len(result.saved))
        self.status_bar.set(msg, None)
        if result.failed:
            lines = "\n".join(f"- {Path(p).name}: {e}" for p, e in result.failed[:10])
            more = t("batch_more", n=len(result.failed) - 10) if len(result.failed) > 10 else ""
            messagebox.showwarning(t("batch_partial_title"), f"{msg}\n\n{t('batch_failed_list')}\n{lines}{more}")
        else:
            messagebox.showinfo(t("batch_done_title"), msg)

    def _on_paste(self, event) -> None:
        """v3.4: Ctrl+V. 클립보드에 이미지가 있으면 처리, 파일 목록이면 드롭과 동일하게 처리."""
        # 입력칸(W x H 등)에서의 붙여넣기는 그대로 둔다.
        if event.widget.winfo_class() in ("Entry", "TEntry", "TCombobox", "Text"):
            return
        if self._processing:
            return
        try:
            data = ImageGrab.grabclipboard()
        except Exception as e:
            logger.exception("grabclipboard failed")
            messagebox.showerror(t("paste_fail_title"), t("paste_read_fail", e=e))
            return
        if isinstance(data, list):
            self.drop_zone.dispatch_paths([str(x) for x in data])
            return
        if data is None:
            self.status_bar.set(t("paste_empty"), None)
            return
        img = data
        # 완전 불투명 알파는 버린다. 알파 마스크 경로(L11)로 가면 전체가 한 객체로 잡힘.
        if img.mode == "RGBA" and img.getchannel("A").getextrema()[0] == 255:
            img = img.convert("RGB")
        try:
            tmp_dir = Path(tempfile.gettempdir()) / "MultiObjectExtractor"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = tmp_dir / f"clipboard_{datetime.now():%Y%m%d_%H%M%S}.png"
            img.save(tmp_path, format="PNG")
        except Exception as e:
            logger.exception("save clipboard image failed")
            messagebox.showerror(t("paste_fail_title"), t("paste_save_fail", e=e))
            return
        logger.info(f"clipboard image pasted -> {tmp_path}")
        self._on_file_selected(str(tmp_path), follow_source_dir=False)

    def _worker_process(self, path: str, settings: UserSettings) -> None:
        try:
            # lazy import so GUI module can load even before pipeline.py exists
            from src.core.pipeline import extract_and_compose

            def cb(msg: str, ratio: float) -> None:
                self.queue.put(("progress", msg, ratio))

            result = extract_and_compose(
                path,
                progress_cb=cb,
                canvas_w=settings.canvas_w,
                canvas_h=settings.canvas_h,
                fill_ratio=settings.fill_ratio,
                close_kernel=settings.close_kernel,
                split_kernel=settings.split_kernel,
                source_bg=parse_hex(settings.source_bg),
                output_bg=parse_hex(settings.output_bg),
                keep_background=settings.keep_background,
            )
            self.queue.put(("done", result))
        except Exception as e:
            logger.exception("worker_process failed")
            self.queue.put(("extract_error", str(e), self._load_for_preview(path)))

    @staticmethod
    def _load_for_preview(path: str):
        """v3.8: 검출에 실패해도 스포이드로 배경색을 찍을 수 있게 원본만 담은 결과. 못 읽으면 None."""
        from src.core.image_processor import load_image
        from src.core.pipeline import ExtractionResult

        try:
            return ExtractionResult(source_path=path, objects=[], source_image=load_image(path))
        except Exception:
            logger.warning(f"preview load failed: {path}", exc_info=True)
            return None

    def _poll_queue(self) -> None:
        # If the window is destroyed mid-processing, stop polling. Worker threads
        # are daemons and will exit when the process does.
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return

        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "progress":
                    _, msg, ratio = item
                    self.status_bar.set(msg, ratio)
                elif kind == "done":
                    _, result = item
                    self._on_extraction_done(result)
                elif kind == "box_done":
                    _, op, idx, obj = item
                    self._on_box_done(op, idx, obj)
                elif kind == "box_error":
                    _, msg = item
                    self._on_box_error(msg)
                elif kind == "batch_done":
                    _, batch_result = item
                    self._on_batch_done(batch_result)
                elif kind == "saved":
                    _, saved_paths, out_dir = item
                    self._handle_saved(saved_paths, out_dir)
                elif kind == "extract_error":
                    _, msg, source_only = item
                    self._on_extraction_error(msg, source_only)
                elif kind == "save_error":
                    _, msg = item
                    self._on_save_error(msg)
        except queue.Empty:
            pass
        except tk.TclError:
            logger.debug("poll_queue saw TclError (root destroyed)", exc_info=True)
            return
        self.root.after(50, self._poll_queue)

    def _on_extraction_done(self, result) -> None:
        # Pipeline raises ValueError on zero detections, so `objects` is always non-empty here.
        # Defensive code for empty objects was removed; if the contract changes, surface a
        # warning via _on_extraction_error or update the pipeline contract.
        self._set_processing_state(False)
        self.current_result = result
        objects = list(result.objects)
        bboxes = [o.bbox for o in objects]
        source = result.source_image

        if source is not None:
            self.drop_zone.show_preview(source, bboxes)

        self.gallery.set_objects(objects)
        self.status_bar.set_object_count(len(objects))
        self.status_bar.set(
            t("status_detected", n=len(objects), sel=sum(o.auto_selected for o in objects)),
            None,
        )
        self._set_controls_enabled(bool(objects))

    # ------------------------------------------------------------------ v3.6 box edit

    def _on_box_edit(self, op: str, idx: int | list[int] | None, box) -> None:
        """미리보기에서 영역을 조정(change) / 추가(add) / 삭제(delete) 했을 때."""
        result = self.current_result
        if result is None or self._processing:
            self._sync_preview_boxes()
            return
        if op == "delete":
            self._sync_checks_into_objects()
            for i in sorted(idx, reverse=True):
                removed = result.objects.pop(i)
                logger.info(f"box deleted idx={i} bbox={removed.bbox.x},{removed.bbox.y}")
            self._refresh_after_box_edit(selected=None)
            return

        logger.info(f"box {op} idx={idx} box={box}")
        self.status_bar.set(t("status_recropping"), 0.5)
        self._set_processing_state(True)
        threading.Thread(
            target=self._worker_box,
            args=(result, op, idx, box, self._settings),
            daemon=True,
        ).start()

    def _worker_box(self, result, op: str, idx, box, settings: UserSettings) -> None:
        try:
            from src.core.pipeline import compose_box

            obj = compose_box(
                result,
                box,
                canvas_w=settings.canvas_w,
                canvas_h=settings.canvas_h,
                fill_ratio=settings.fill_ratio,
                source_bg=parse_hex(settings.source_bg),
                output_bg=parse_hex(settings.output_bg),
                keep_background=settings.keep_background,
            )
            self.queue.put(("box_done", op, idx, obj))
        except Exception as e:
            logger.exception("worker_box failed")
            self.queue.put(("box_error", str(e)))

    def _on_box_done(self, op: str, idx, obj) -> None:
        self._set_processing_state(False)
        result = self.current_result
        if result is None:
            return
        self._sync_checks_into_objects()
        if op == "change" and idx is not None and idx < len(result.objects):
            result.objects[idx] = obj
            selected = idx
        else:
            result.objects.append(obj)
            selected = len(result.objects) - 1
        self._refresh_after_box_edit(selected=selected)

    def _on_box_error(self, message: str) -> None:
        self._set_processing_state(False)
        self._sync_preview_boxes()
        self.status_bar.set(t("status_recrop_fail"), None)
        messagebox.showerror(t("recrop_fail_title"), t("recrop_fail_msg", e=message))

    def _sync_checks_into_objects(self) -> None:
        """갤러리를 다시 그려도 사용자의 체크 상태가 유지되도록 auto_selected 에 기록."""
        if self.current_result is None:
            return
        selected = set(self.gallery.get_selected_indices())
        for i, o in enumerate(self.current_result.objects):
            o.auto_selected = i in selected

    def _sync_preview_boxes(self, selected: int | None = None) -> None:
        if self.current_result is None:
            return
        self.drop_zone.set_boxes([o.bbox for o in self.current_result.objects], selected=selected)

    def _refresh_after_box_edit(self, selected: int | None) -> None:
        from src.core.pipeline import renumber_objects

        result = self.current_result
        renumber_objects(result)
        objects = result.objects
        self.gallery.set_objects(objects)
        self._sync_preview_boxes(selected=selected)
        self.status_bar.set_object_count(len(objects))
        self.status_bar.set(
            t("status_edited", n=len(objects), sel=sum(o.auto_selected for o in objects)),
            None,
        )
        self._set_controls_enabled(bool(objects))

    def _on_extraction_error(self, message: str, source_only=None) -> None:
        self._set_processing_state(False)
        if source_only is not None:
            self.current_result = source_only
            self.drop_zone.show_preview(source_only.source_image, [])
            self.gallery.set_objects([])
        self.status_bar.set(t("status_failed"), None)
        messagebox.showerror(t("fail_title"), message)

    def _on_save_error(self, message: str) -> None:
        self._set_processing_state(False)
        self.status_bar.set(t("status_save_failed"), None)
        messagebox.showerror(t("save_fail_title"), message)

    # ------------------------------------------------------------------ v3.7 language

    def _on_language_selected(self, _event=None) -> None:
        """언어 콤보 선택 시 설정을 저장하고 화면을 새 언어로 다시 그린다."""
        code = next((c for c, name in LANGUAGE_NAMES.items() if name == self.lang_var.get()), None)
        if code is None or code == self._settings.language:
            return
        if self._processing:
            self.lang_var.set(LANGUAGE_NAMES[self._settings.language])
            return
        self._settings.language = code
        try:
            save_settings(self._settings)
        except Exception:
            logger.exception("save_settings (language) failed (non-fatal)")
        self.apply_language(code)

    def apply_language(self, code: str) -> None:
        """결과/체크/저장 위치/포맷을 유지한 채 UI 를 새 언어로 다시 만든다."""
        set_language(code)
        self._sync_checks_into_objects()
        fmt = self.format_var.get() or "PNG"
        for child in self.root.winfo_children():
            child.destroy()
        self._build_ui()
        self.format_var.set(fmt)
        result = self.current_result
        if result is None:
            return
        for o in result.objects:
            if o.warning:
                o.warning = t("warn_small", w=o.bbox.w, h=o.bbox.h)
        self.drop_zone.show_preview(result.source_image, [o.bbox for o in result.objects])
        self.gallery.set_objects(result.objects)
        self.status_bar.set_object_count(len(result.objects))
        self._set_controls_enabled(bool(result.objects))

    # ------------------------------------------------------------------ v3.8 eyedropper

    def _on_pick_color(self, key: str) -> None:
        """설정 바의 스포이드 클릭. 미리보기에서 찍은 색을 key 입력칸에 넣는다 (반영은 '적용')."""

        def on_color(color: tuple[int, int, int] | None) -> None:
            if color is None:
                self.status_bar.set(t("status_pick_cancelled"), None)
                return
            code = to_hex(color)
            logger.info(f"color picked {key}={code}")
            self.settings_bar.set_color(key, code)
            self.status_bar.set(t("status_picked", label=t(key), color=code), None)

        if self.drop_zone.start_pick(on_color):
            self.status_bar.set(t("status_picking", label=t(key)), None)
        else:
            self.status_bar.set(t("pick_no_image"), None)

    def _on_select_all(self) -> None:
        self.gallery.select_all()

    def _on_deselect_all(self) -> None:
        self.gallery.deselect_all()

    def _on_settings_apply(self, settings: UserSettings) -> None:
        """설정 바 '적용' 클릭 시. 설정 저장 후 같은 이미지로 재검출."""
        if self._processing:
            messagebox.showinfo(t("busy_title"), t("busy_settings"))
            return

        # last_output_dir 은 별도 흐름에서 관리. 적용 시점에 덮어쓰지 않도록 보존.
        settings.last_output_dir = self._settings.last_output_dir
        settings.use_subfolder = self._settings.use_subfolder
        settings.language = self._settings.language
        self._settings = settings
        try:
            save_settings(settings)
        except Exception:
            logger.exception("save_settings failed (non-fatal)")

        # 소스 이미지가 없으면 적용만 하고 다음 드롭부터 반영.
        if not self._current_source_path:
            self.status_bar.set(t("settings_saved"), None)
            return

        # 같은 이미지로 재검출.
        logger.info(
            f"re-running extraction with new settings "
            f"canvas={settings.canvas_w}x{settings.canvas_h} "
            f"fill={settings.fill_ratio} close_k={settings.close_kernel} split_k={settings.split_kernel} "
            f"source_bg={settings.source_bg} output_bg={settings.output_bg} "
            f"keep_bg={settings.keep_background}"
        )
        self.current_result = None
        self.gallery.clear()
        self.drop_zone.show_idle()
        self.status_bar.set(t("status_reanalyzing"), 0.0)
        self.status_bar.set_object_count(0)
        self._set_processing_state(True)
        threading.Thread(
            target=self._worker_process,
            args=(self._current_source_path, self._settings),
            daemon=True,
        ).start()

    def _on_pick_output_dir(self) -> None:
        """Open a folder picker and remember the selection. No save side-effect."""
        initial = self._output_dir if self._output_dir.exists() else DEFAULT_OUTPUT_DIR
        chosen = filedialog.askdirectory(
            title=t("pick_dir_title"),
            initialdir=str(initial),
            mustexist=False,
        )
        if not chosen:
            return
        out_dir = Path(chosen)
        try:
            ensure_dir(out_dir)
        except Exception as e:
            logger.exception("pick_output_dir mkdir failed")
            messagebox.showerror(t("dir_error_title"), t("dir_error_msg", e=e))
            return
        self._set_output_dir(out_dir)
        logger.info(f"output dir set to {out_dir}")

    def _on_subfolder_toggled(self) -> None:
        self._settings.use_subfolder = bool(self.subfolder_var.get())
        try:
            save_settings(self._settings)
        except Exception:
            logger.exception("save_settings (use_subfolder) failed (non-fatal)")

    def _set_output_dir(self, out_dir: Path) -> None:
        """현재 출력 폴더를 갱신하고 path 라벨 + UserSettings 에 영속화."""
        self._output_dir = out_dir
        self.path_var.set(str(out_dir))
        self._settings.last_output_dir = str(out_dir)
        try:
            save_settings(self._settings)
        except Exception:
            logger.exception("save_settings (last_output_dir) failed (non-fatal)")

    def _on_run(self) -> None:
        if self.current_result is None:
            return
        selected = self.gallery.get_selected_indices()
        if not selected:
            messagebox.showinfo(
                t("none_selected_title"), t("none_selected_msg")
            )
            return

        from src.core.pipeline import resolve_save_dir

        try:
            base_dir = ensure_dir(self._output_dir)
            out_dir = ensure_dir(
                resolve_save_dir(base_dir, self.current_result.source_path, self.subfolder_var.get())
            )
        except Exception as e:
            logger.exception("output dir mkdir failed at run")
            messagebox.showerror(t("dir_error_title"), t("dir_error_msg", e=e))
            return

        # 폴더가 ensure_dir 로 새로 만들어졌을 수 있으니 영속화 갱신. 하위 폴더가 아닌 기준 폴더를 기억.
        self._set_output_dir(base_dir)
        fmt = self.format_var.get() or "PNG"

        self.status_bar.set(t("status_saving"), 0.0)
        self._set_processing_state(True)
        threading.Thread(
            target=self._worker_save,
            args=(self.current_result, selected, out_dir, fmt),
            daemon=True,
        ).start()

    def _worker_save(self, result, selected, out_dir: Path, fmt: str) -> None:
        try:
            from src.core.pipeline import save_selected

            saved = save_selected(result, selected, str(out_dir), format=fmt)
            self.queue.put(("saved", saved, out_dir))
        except Exception as e:
            logger.exception("worker_save failed")
            self.queue.put(("save_error", str(e)))

    def _on_open_output_dir(self) -> None:
        target = self._output_dir if self._output_dir.exists() else ensure_dir(DEFAULT_OUTPUT_DIR)
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                import subprocess

                subprocess.Popen(["open", str(target)])
            else:
                import subprocess

                subprocess.Popen(["xdg-open", str(target)])
        except Exception as e:
            logger.exception("open_output_dir failed")
            messagebox.showerror(t("open_dir_fail"), str(e))

    def _handle_saved(self, saved_paths, out_dir: Path) -> None:
        self._set_processing_state(False)
        self.status_bar.set(t("status_saved", n=len(saved_paths)), None)
        messagebox.showinfo(
            t("saved_title"),
            t("saved_msg", n=len(saved_paths), dir=out_dir),
        )
