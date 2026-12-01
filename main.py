"""MarkerMD エントリポイント。

使い方: python main.py （通常は run.bat から起動する）
ログは画面表示に加えて logs/markermd.log へも残す。
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_DIR = Path(__file__).parent


def setup_logging() -> None:
    log_dir = APP_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "markermd.log",
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def main() -> int:
    setup_logging()
    logging.getLogger("markermd").info("MarkerMD starting")
    from PySide6.QtWidgets import QApplication, QMessageBox

    import envsetup
    from gui import MainWindow

    app = QApplication(sys.argv)

    marker_dirs = None
    if envsetup.is_frozen():
        # 配布版：初回はセットアップを済ませてからメイン画面へ
        if not envsetup.is_setup_done():
            from setup_dialog import SetupDialog

            dlg = SetupDialog()
            dlg.start()
            if dlg.exec() != 1 or not envsetup.is_setup_done():
                QMessageBox.warning(
                    None,
                    "MarkerMD",
                    "セットアップが完了しなかったため終了します。\n"
                    "もう一度起動すると、セットアップから再開します。",
                )
                return 1
        marker_dirs = [envsetup.env_python_dir() / "Scripts"]

    window = MainWindow(marker_dirs)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
