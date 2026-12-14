# tkinter 메인 윈도우를 부팅하는 진입점.
from src.i18n import set_language, t
from src.utils.logger import get_logger, setup_logger


def _show_fatal_dialog(message: str) -> None:
    """Best-effort error dialog when the main GUI cannot start."""
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror(t("fatal_title"), message)
        root.destroy()
    except Exception:
        pass  # logger already captured the original failure; nothing more to do


def main() -> None:
    setup_logger()
    logger = get_logger(__name__)

    from src.utils.settings import load_settings

    set_language(load_settings().language)

    try:
        import sv_ttk
        from tkinterdnd2 import TkinterDnD

        from src.gui.main_window import MainWindow
    except Exception:
        logger.exception("failed to import GUI dependencies")
        _show_fatal_dialog(
            t("fatal_deps")
        )
        raise

    logger.info("starting Multi-Object Extractor")
    try:
        root = TkinterDnD.Tk()
        sv_ttk.set_theme("light")
        MainWindow(root)
        root.mainloop()
    except Exception:
        logger.exception("main loop crashed")
        _show_fatal_dialog(t("fatal_crash"))
        raise
