"""配布版（EXE）の実行環境まわり（Qt 非依存）。

配布版はポータブル Python 3.12 を同梱する。初回起動時にそれを
書き込み可能な作業フォルダへコピーし、marker-pdf をインストールする。
開発時（ソースから実行）にはこのモジュールは使わない。
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    """PyInstaller で固めた EXE として動いているか。"""
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """EXE（開発時はこのファイル）のあるフォルダ。"""
    if is_frozen():
        return Path(sys.executable).parent
    return Path(__file__).parent


def bundled_python_dir() -> Path:
    """同梱ポータブル Python の場所（EXE の隣の python フォルダ）。"""
    return app_dir() / "python"


def resolve_env_dir() -> Path:
    """書き込み可能な作業フォルダを決める。

    EXE の隣の data フォルダを優先し、書けない場合は
    %LOCALAPPDATA%\\MarkerMD を使う。
    """
    beside = app_dir() / "data"
    try:
        beside.mkdir(parents=True, exist_ok=True)
        probe = beside / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return beside
    except OSError:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        d = Path(base) / "MarkerMD"
        d.mkdir(parents=True, exist_ok=True)
        return d


def env_python_dir() -> Path:
    return resolve_env_dir() / "python"


def env_python_exe() -> Path:
    return env_python_dir() / "python.exe"


def marker_exe() -> Path:
    """セットアップ後にできる marker_single のパス。"""
    return env_python_dir() / "Scripts" / "marker_single.exe"


def is_setup_done() -> bool:
    return marker_exe().is_file()


def prepare_python() -> Path:
    """同梱 Python を作業フォルダへコピーする（コピー済みなら何もしない）。"""
    dest = env_python_dir()
    if (dest / "python.exe").is_file():
        return dest
    src = bundled_python_dir()
    if not (src / "python.exe").is_file():
        raise FileNotFoundError(f"同梱 Python が見つかりません: {src}")
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    return dest


def install_commands() -> list[list[str]]:
    """初回セットアップで実行するコマンド列。"""
    py = str(env_python_exe())
    return [
        [py, "-m", "pip", "install", "--upgrade", "pip"],
        [py, "-m", "pip", "install", "marker-pdf", "pypdf"],
    ]
