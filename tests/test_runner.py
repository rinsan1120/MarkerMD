import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import runner


def test_build_command_minimal():
    cmd = runner.build_command(
        Path("marker_single"), Path("a/b.pdf"), Path("out")
    )
    assert cmd[0] == "marker_single"
    assert "a/b.pdf" in cmd[1] or cmd[1].endswith("b.pdf")
    assert cmd[cmd.index("--output_dir") + 1] == "out"
    assert cmd[cmd.index("--output_format") + 1] == "markdown"
    assert "--page_range" not in cmd
    assert "--disable_ocr" not in cmd
    assert "--force_ocr" not in cmd


def test_build_command_full():
    cmd = runner.build_command(
        Path("marker_single"),
        Path("x.pdf"),
        Path("out"),
        page_range=" 0-99,150-199 ",
        ocr_mode="disable",
    )
    assert cmd[cmd.index("--page_range") + 1] == "0-99,150-199"
    assert "--disable_ocr" in cmd


def test_build_command_force_ocr():
    cmd = runner.build_command(
        Path("marker_single"), Path("x.pdf"), Path("out"), ocr_mode="force"
    )
    assert "--force_ocr" in cmd


def test_build_command_bad_mode():
    try:
        runner.build_command(
            Path("marker_single"), Path("x.pdf"), Path("out"), ocr_mode="??"
        )
    except ValueError:
        return
    raise AssertionError("ValueError expected")


def test_expected_output_md():
    p = runner.expected_output_md(Path("out"), Path("docs/manual.pdf"))
    assert p == Path("out") / "manual" / "manual.md"
