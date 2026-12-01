import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import envsetup
import runner


def test_install_commands_shape():
    cmds = envsetup.install_commands()
    assert len(cmds) == 2
    assert cmds[0][1:] == ["-m", "pip", "install", "--upgrade", "pip"]
    assert "marker-pdf" in cmds[1]
    assert cmds[0][0].endswith("python.exe")


def test_marker_exe_under_env_python():
    p = envsetup.marker_exe()
    assert p.name == "marker_single.exe"
    assert p.parent.name == "Scripts"


def test_find_marker_single_extra_dirs(tmp_path):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    fake = scripts / "marker_single.exe"
    fake.write_bytes(b"fake")
    found = runner.find_marker_single([scripts])
    assert found == fake


def test_is_setup_done_false_when_missing(tmp_path, monkeypatch=None):
    # marker_exe が存在しないパスを向くよう差し替えて確認する
    original = envsetup.marker_exe
    envsetup.marker_exe = lambda: tmp_path / "nope" / "marker_single.exe"
    try:
        assert envsetup.is_setup_done() is False
    finally:
        envsetup.marker_exe = original
