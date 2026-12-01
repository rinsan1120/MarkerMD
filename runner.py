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


def find_marker_single(extra_dirs: list[Path] | None = None) -> Path | None:
    """marker_single 実行ファイルを探す。

    優先順位:
    1. extra_dirs（配布版のセットアップ先など）
    2. この Python と同じ環境（.venv の Scripts/bin）
    3. PATH 上
    """
    for d in extra_dirs or []:
        for name in ("marker_single.exe", "marker_single"):
            candidate = d / name
            if candidate.is_file():
                return candidate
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


def page_count(pdf: Path) -> int | None:
    """PDF のページ数を返す。読めなければ None（分割せず単体変換に倒す）。"""
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(pdf)).pages)
    except Exception:
        return None


def compute_ranges(total_pages: int, chunk: int) -> list[tuple[int, int]]:
    """0始まり・両端含むページ範囲のリストを作る。

    例： total=250, chunk=100 → [(0, 99), (100, 199), (200, 249)]
    """
    if total_pages <= 0 or chunk <= 0:
        return []
    ranges = []
    start = 0
    while start < total_pages:
        ranges.append((start, min(start + chunk, total_pages) - 1))
        start += chunk
    return ranges


def range_label(start0: int, end0: int) -> str:
    """ファイル名用のラベル。0始まり範囲を1始まり表記にする。

    例： (0, 99) → "p0001-0100"
    """
    return f"p{start0 + 1:04d}-{end0 + 1:04d}"


def assemble_chunks(
    chunks: list[tuple[Path, str]], dest_dir: Path, stem: str
) -> list[Path]:
    """分割変換の成果物を dest_dir へ集める。

    chunks は (その範囲を実行したときの output_dir, ラベル) のリスト。
    各範囲の <output_dir>/<stem>/<stem>.md を <dest_dir>/<stem>_<ラベル>.md
    へ改名コピーし、同じフォルダにある画像も dest_dir へコピーする
    （Markdown 内の画像参照は相対パスのため、同居させれば壊れない）。
    戻り値は集まった Markdown のパス一覧。
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    produced: list[Path] = []
    for out_dir, label in chunks:
        src_dir = out_dir / stem
        src_md = src_dir / f"{stem}.md"
        if not src_md.is_file():
            continue
        for f in src_dir.iterdir():
            if f.is_file() and f.name != src_md.name:
                target = dest_dir / f.name
                if not target.exists():
                    shutil.copy2(f, target)
        dest_md = dest_dir / f"{stem}_{label}.md"
        shutil.copy2(src_md, dest_md)
        produced.append(dest_md)
    return produced
