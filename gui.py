"""MarkerMD のメインウィンドウ（PySide6）。

PDF をドラッグ＆ドロップで並べ、設定を決めて「変換開始」を押すと、
裏で marker_single を 1 ファイルずつ実行し、ログと進捗を表示する。
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import runner

log = logging.getLogger("markermd.gui")

STATUS_WAIT = "待機"
STATUS_RUN = "変換中…"
STATUS_OK = "完了"
STATUS_NG = "失敗"


class DropListWidget(QListWidget):
    """PDF のドラッグ＆ドロップを受け付けるリスト。"""

    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = []
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.is_file() and p.suffix.lower() == ".pdf":
                paths.append(p)
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class ConvertWorker(QObject):
    """marker_single を 1 ファイルずつ実行するワーカー（別スレッド）。"""

    line_out = Signal(str)
    file_started = Signal(int, str)
    file_finished = Signal(int, bool, str)
    all_finished = Signal(int, int)  # 成功数, 失敗数

    def __init__(self, jobs: list[dict], marker_dirs: list[Path] | None = None):
        super().__init__()
        self.jobs = jobs
        self.marker_dirs = marker_dirs
        self._proc: subprocess.Popen | None = None
        self._cancelled = False

    def cancel(self):
        self._cancelled = True
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()

    def _run_marker(self, cmd: list[str]) -> int:
        """marker_single を 1 回実行し、出力行を流して終了コードを返す。"""
        self.line_out.emit(f"[実行] {' '.join(cmd)}")
        log.info("run: %s", " ".join(cmd))
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        kwargs: dict = {}
        if sys.platform.startswith("win"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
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
        except Exception as exc:  # 起動失敗など
            self.line_out.emit(f"[エラー] 実行に失敗しました: {exc}")
            log.exception("failed to run marker_single")
            rc = -1
        self._proc = None
        return rc

    def _convert_one(
        self, marker_exe: Path, job: dict, pdf: Path, out_dir: Path
    ) -> bool:
        """分割しない通常変換。成功したら True。"""
        cmd = runner.build_command(
            marker_exe,
            pdf,
            out_dir,
            page_range=job["page_range"],
            ocr_mode=job["ocr_mode"],
        )
        rc = self._run_marker(cmd)
        md = runner.expected_output_md(out_dir, pdf)
        success = rc == 0 and md.is_file()
        if success:
            self.line_out.emit(f"[完了] {md}")
        else:
            self.line_out.emit(
                f"[失敗] 終了コード={rc} / 出力予定: {md}（存在しません）"
                if rc == 0
                else f"[失敗] 終了コード={rc}"
            )
        return success

    def _convert_split(
        self, marker_exe: Path, job: dict, pdf: Path, out_dir: Path, total: int
    ) -> bool:
        """ページ範囲ごとに区切って変換し、成果物を 1 フォルダへ集める。"""
        import shutil as _shutil
        import tempfile

        ranges = runner.compute_ranges(total, job["split_pages"])
        self.line_out.emit(
            f"[分割] 全 {total} ページを {len(ranges)} 範囲に分けて変換します"
        )
        dest_dir = out_dir / pdf.stem
        chunks: list[tuple[Path, str]] = []
        tmp_root = Path(tempfile.mkdtemp(prefix="markermd_"))
        try:
            for n, (s, e) in enumerate(ranges, start=1):
                if self._cancelled:
                    self.line_out.emit("[情報] 中断されました。")
                    return False
                label = runner.range_label(s, e)
                self.line_out.emit(f"[分割] {n}/{len(ranges)} 範囲 {label}")
                chunk_out = tmp_root / f"part{n:03d}"
                cmd = runner.build_command(
                    marker_exe,
                    pdf,
                    chunk_out,
                    page_range=f"{s}-{e}",
                    ocr_mode=job["ocr_mode"],
                )
                rc = self._run_marker(cmd)
                if rc != 0:
                    self.line_out.emit(
                        f"[失敗] 範囲 {label} の変換が終了コード {rc} で終わりました"
                    )
                    return False
                chunks.append((chunk_out, label))
            produced = runner.assemble_chunks(chunks, dest_dir, pdf.stem)
            if len(produced) != len(ranges):
                self.line_out.emit(
                    f"[失敗] 分割結果が揃いません（{len(produced)}/{len(ranges)} 範囲）"
                )
                return False
            for p in produced:
                self.line_out.emit(f"[完了] {p}")
            return True
        finally:
            _shutil.rmtree(tmp_root, ignore_errors=True)

    def run(self):
        ok = ng = 0
        marker_exe = runner.find_marker_single(self.marker_dirs)
        if marker_exe is None:
            self.line_out.emit(
                "[エラー] marker_single が見つかりません。setup.bat を実行済みか確認してください。"
            )
            self.all_finished.emit(0, len(self.jobs))
            return
        self.line_out.emit(f"[情報] 使用する marker_single: {marker_exe}")
        for i, job in enumerate(self.jobs):
            if self._cancelled:
                self.line_out.emit("[情報] 中断されました。")
                break
            pdf: Path = job["pdf"]
            out_dir: Path = job["output_dir"]
            self.file_started.emit(i, pdf.name)
            split = int(job.get("split_pages") or 0)
            success = False
            if split > 0 and not job["page_range"].strip():
                total = runner.page_count(pdf)
                if total is None:
                    self.line_out.emit(
                        "[情報] ページ数を読めなかったため、分割せずに変換します"
                    )
                    success = self._convert_one(marker_exe, job, pdf, out_dir)
                elif total <= split:
                    success = self._convert_one(marker_exe, job, pdf, out_dir)
                else:
                    success = self._convert_split(
                        marker_exe, job, pdf, out_dir, total
                    )
            else:
                if split > 0:
                    self.line_out.emit(
                        "[情報] ページ範囲が指定されているため、分割は行いません"
                    )
                success = self._convert_one(marker_exe, job, pdf, out_dir)
            if success:
                ok += 1
            else:
                ng += 1
            self.file_finished.emit(i, success, "")
        self.all_finished.emit(ok, ng)


class MainWindow(QMainWindow):
    def __init__(self, marker_dirs: list[Path] | None = None):
        super().__init__()
        self.marker_dirs = marker_dirs
        self.setWindowTitle("MarkerMD - PDFをMarkdownへ")
        self.resize(880, 640)
        self.settings = QSettings("rinsan1120", "MarkerMD")
        self.thread: QThread | None = None
        self.worker: ConvertWorker | None = None
        self.item_paths: list[Path] = []

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        layout.addWidget(QLabel("PDFをここへドラッグ＆ドロップ（複数可）"))
        self.list_widget = DropListWidget()
        self.list_widget.files_dropped.connect(self.add_files)
        layout.addWidget(self.list_widget, stretch=3)

        btn_row = QHBoxLayout()
        self.add_btn = QPushButton("ファイル追加…")
        self.add_btn.clicked.connect(self.choose_files)
        self.remove_btn = QPushButton("選択を削除")
        self.remove_btn.clicked.connect(self.remove_selected)
        self.clear_btn = QPushButton("全て消す")
        self.clear_btn.clicked.connect(self.clear_files)
        btn_row.addWidget(self.add_btn)
        btn_row.addWidget(self.remove_btn)
        btn_row.addWidget(self.clear_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        # --- 設定 ---
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("出力先フォルダ"))
        self.output_edit = QLineEdit()
        default_out = self.settings.value(
            "output_dir", str(Path(__file__).parent / "output")
        )
        self.output_edit.setText(str(default_out))
        out_row.addWidget(self.output_edit, stretch=1)
        self.out_browse_btn = QPushButton("参照…")
        self.out_browse_btn.clicked.connect(self.choose_output_dir)
        out_row.addWidget(self.out_browse_btn)
        self.open_out_btn = QPushButton("出力先を開く")
        self.open_out_btn.clicked.connect(self.open_output_dir)
        out_row.addWidget(self.open_out_btn)
        layout.addLayout(out_row)

        range_row = QHBoxLayout()
        range_row.addWidget(QLabel("ページ範囲"))
        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText("例： 0-99,150-199（空欄で全ページ）")
        range_row.addWidget(self.range_edit, stretch=1)
        layout.addLayout(range_row)

        split_row = QHBoxLayout()
        split_row.addWidget(QLabel("分割"))
        self.split_spin = QSpinBox()
        self.split_spin.setRange(0, 10000)
        self.split_spin.setValue(100)
        self.split_spin.setSpecialValueText("分割しない")
        self.split_spin.setSuffix(" ページごと")
        split_row.addWidget(self.split_spin)
        split_row.addWidget(
            QLabel("（大きなPDFをページ範囲ごとに区切って変換し、ファイルを分けます）")
        )
        split_row.addStretch(1)
        layout.addLayout(split_row)

        ocr_row = QHBoxLayout()
        ocr_row.addWidget(QLabel("OCR"))
        self.ocr_group = QButtonGroup(self)
        self.ocr_auto = QRadioButton("おまかせ")
        self.ocr_disable = QRadioButton("OCRしない（文字レイヤーのみ）")
        self.ocr_force = QRadioButton("OCR強制")
        self.ocr_auto.setChecked(True)
        for rb in (self.ocr_auto, self.ocr_disable, self.ocr_force):
            self.ocr_group.addButton(rb)
            ocr_row.addWidget(rb)
        ocr_row.addStretch(1)
        layout.addLayout(ocr_row)

        run_row = QHBoxLayout()
        self.run_btn = QPushButton("変換開始")
        self.run_btn.clicked.connect(self.start_convert)
        self.cancel_btn = QPushButton("中断")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_convert)
        run_row.addWidget(self.run_btn)
        run_row.addWidget(self.cancel_btn)
        run_row.addStretch(1)
        layout.addLayout(run_row)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status_label = QLabel("待機中")
        layout.addWidget(self.status_label)

        layout.addWidget(QLabel("ログ"))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        layout.addWidget(self.log_view, stretch=2)

    # ---------- ファイル一覧 ----------
    def add_files(self, paths: list[Path]):
        for p in paths:
            if p in self.item_paths:
                continue
            self.item_paths.append(p)
            item = QListWidgetItem(f"{p.name}　[{STATUS_WAIT}]")
            item.setToolTip(str(p))
            self.list_widget.addItem(item)
        self._log(f"[情報] {len(paths)} 件を受け付けました（合計 {len(self.item_paths)} 件）")

    def choose_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "PDFを選ぶ", "", "PDFファイル (*.pdf)"
        )
        self.add_files([Path(f) for f in files])

    def remove_selected(self):
        for item in self.list_widget.selectedItems():
            row = self.list_widget.row(item)
            self.list_widget.takeItem(row)
            del self.item_paths[row]

    def clear_files(self):
        self.list_widget.clear()
        self.item_paths.clear()

    # ---------- 設定 ----------
    def choose_output_dir(self):
        d = QFileDialog.getExistingDirectory(
            self, "出力先フォルダを選ぶ", self.output_edit.text()
        )
        if d:
            self.output_edit.setText(d)

    def open_output_dir(self):
        d = Path(self.output_edit.text())
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(d)  # Windows

    def ocr_mode(self) -> str:
        if self.ocr_disable.isChecked():
            return "disable"
        if self.ocr_force.isChecked():
            return "force"
        return "auto"

    # ---------- 変換 ----------
    def start_convert(self):
        if not self.item_paths:
            QMessageBox.information(self, "MarkerMD", "PDFが1件もありません。")
            return
        output_dir = Path(self.output_edit.text()).expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)
        self.settings.setValue("output_dir", str(output_dir))
        jobs = [
            {
                "pdf": p,
                "output_dir": output_dir,
                "page_range": self.range_edit.text(),
                "ocr_mode": self.ocr_mode(),
                "split_pages": self.split_spin.value(),
            }
            for p in self.item_paths
        ]
        for i in range(self.list_widget.count()):
            self._set_item_status(i, STATUS_WAIT)
        self.progress.setMaximum(len(jobs))
        self.progress.setValue(0)
        self._set_running(True)
        self._log(f"[情報] 変換を開始します（{len(jobs)} 件）")

        self.thread = QThread(self)
        self.worker = ConvertWorker(jobs, self.marker_dirs)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.line_out.connect(self._log)
        self.worker.file_started.connect(self._on_file_started)
        self.worker.file_finished.connect(self._on_file_finished)
        self.worker.all_finished.connect(self._on_all_finished)
        self.worker.all_finished.connect(self.thread.quit)
        self.thread.finished.connect(self._on_thread_finished)
        self.thread.start()

    def cancel_convert(self):
        if self.worker:
            self.worker.cancel()
            self._log("[情報] 中断を要求しました。")

    def _on_file_started(self, index: int, name: str):
        self._set_item_status(index, STATUS_RUN)
        self.status_label.setText(f"変換中： {name}")

    def _on_file_finished(self, index: int, success: bool, _md: str):
        self._set_item_status(index, STATUS_OK if success else STATUS_NG)
        self.progress.setValue(self.progress.value() + 1)

    def _on_all_finished(self, ok: int, ng: int):
        self.status_label.setText(f"終了： 成功 {ok} 件 / 失敗 {ng} 件")
        self._log(f"[情報] 全て終了しました。成功 {ok} 件 / 失敗 {ng} 件")

    def _on_thread_finished(self):
        self._set_running(False)
        self.thread = None
        self.worker = None

    def _set_running(self, running: bool):
        self.run_btn.setEnabled(not running)
        self.cancel_btn.setEnabled(running)
        self.add_btn.setEnabled(not running)
        self.remove_btn.setEnabled(not running)
        self.clear_btn.setEnabled(not running)

    def _set_item_status(self, index: int, status: str):
        item = self.list_widget.item(index)
        if item is None:
            return
        name = self.item_paths[index].name
        item.setText(f"{name}　[{status}]")

    def _log(self, line: str):
        self.log_view.appendPlainText(line)
        log.info(line)
