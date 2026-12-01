"""MarkerMD の変換実行まわり（Qt非依存）。

marker_single コマンドの組み立て、実行ファイルの探索、出力先の
予測を行う。GUI からもテストからも同じ関数を使う。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

# OCRモード: auto=おまかせ / disable=OCRしない / force=OCR強制
OCR_MODES = ("auto", "disable", "force")


def find_marker_single() -> Path | None:
    """marker_single 実行ファイルを探す。

    優先順位:
    1. この Python と同じ環境（.venv の Scripts/bin）
    2. PATH 上
    """
    exe_dir = Path(sys.executable).parent
    names = (
        ["marker_single.exe", "marker_single.cmd", "marker_single"]
        if sys.platform.startswith("win")
        else ["marker_single"]
    )
    for name in names:
        candidate = exe_dir / name
        if candidate.is_file():
            return candidate
    found = shutil.which("marker_single")
    return Path(found) if found else None


def build_command(
    marker_exe: Path,
    pdf: Path,
    output_dir: Path,
    page_range: str = "",
    ocr_mode: str = "auto",
) -> list[str]:
    """marker_single の引数リストを組み立てる。"""
    if ocr_mode not in OCR_MODES:
        raise ValueError(f"unknown ocr_mode: {ocr_mode}")
    cmd = [
        str(marker_exe),
        str(pdf),
        "--output_dir",
        str(output_dir),
        "--output_format",
        "markdown",
    ]
    page_range = page_range.strip()
    if page_range:
        cmd += ["--page_range", page_range]
    if ocr_mode == "disable":
        cmd += ["--disable_ocr"]
    elif ocr_mode == "force":
        cmd += ["--force_ocr"]
    return cmd


def expected_output_md(output_dir: Path, pdf: Path) -> Path:
    """marker_single が書き出す Markdown の予測パス。

    Marker は <output_dir>/<PDFのstem>/<stem>.md に出力する。
    """
    return output_dir / pdf.stem / f"{pdf.stem}.md"
