"""初回セットアップ画面（配布版 EXE 専用）。

同梱 Python を作業フォルダへコピーし、marker-pdf をインストールする。
進捗はログで流し、終わるまでメイン画面には進まない。
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

import envsetup

log = logging.getLogger("markermd.setup")


class SetupWorker(QObject):
    line_out = Signal(str)
    finished_ok = Signal(bool, str)

    def __init__(self):
        super().__init__()
        self._proc: subprocess.Popen | None = None
        self._cancelled = False

    def cancel(self):
        self._cancelled = True
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()

    def run(self):
        try:
            self.line_out.emit("同梱 Python を作業フォルダへコピーしています…")
            dest = envsetup.prepare_python()
            self.line_out.emit(f"コピー先： {dest}")
            for cmd in envsetup.install_commands():
                if self._cancelled:
                    self.finished_ok.emit(False, "中断されました")
                    return
                self.line_out.emit(f"[実行] {' '.join(cmd)}")
                log.info("setup run: %s", " ".join(cmd))
                env = dict(os.environ)
                env["PYTHONUNBUFFERED"] = "1"
                env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
                kwargs: dict = {}
                if sys.platform.startswith("win"):
                    kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    env=env,
                    **kwargs,
                )
                assert self._proc.stdout is not None
                for line in self._proc.stdout:
                    self.line_out.emit(line.rstrip("\n"))
                rc = self._proc.wait()
                self._proc = None
                if rc != 0:
                    self.finished_ok.emit(
                        False, f"インストールが終了コード {rc} で失敗しました"
                    )
                    return
            if envsetup.is_setup_done():
                self.finished_ok.emit(True, "セットアップが完了しました")
            else:
                self.finished_ok.emit(
                    False, "marker_single が生成されませんでした"
                )
        except Exception as exc:
            log.exception("setup failed")
            self.finished_ok.emit(False, f"エラー： {exc}")


class SetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MarkerMD 初回セットアップ")
        self.resize(720, 480)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "初回セットアップを行います。\n"
                "変換エンジン（Marker と PyTorch、数GB）をダウンロードして\n"
                "インストールします。回線によっては 10〜30 分ほどかかります。"
            )
        )
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # 不定進捗
        layout.addWidget(self.progress)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        layout.addWidget(self.log_view, stretch=1)
        self.status_label = QLabel("開始しています…")
        layout.addWidget(self.status_label)
        self.cancel_btn = QPushButton("中断")
        self.cancel_btn.clicked.connect(self._cancel)
        layout.addWidget(self.cancel_btn)

        self.thread = QThread(self)
        self.worker = SetupWorker()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.line_out.connect(self._log)
        self.worker.finished_ok.connect(self._done)
        self.thread.finished.connect(self.thread.deleteLater)

    def start(self):
        self.thread.start()

    def _log(self, line: str):
        self.log_view.appendPlainText(line)
        log.info(line)

    def _cancel(self):
        self.worker.cancel()
        self.status_label.setText("中断しています…")

    def _done(self, ok: bool, message: str):
        self.thread.quit()
        self.status_label.setText(message)
        self._log(f"[結果] {message}")
        if ok:
            self.accept()
        else:
            self.cancel_btn.setText("閉じる")
            self.cancel_btn.clicked.disconnect()
            self.cancel_btn.clicked.connect(self.reject)
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
