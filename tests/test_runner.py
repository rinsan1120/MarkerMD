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


def test_compute_ranges():
    assert runner.compute_ranges(250, 100) == [(0, 99), (100, 199), (200, 249)]
    assert runner.compute_ranges(200, 100) == [(0, 99), (100, 199)]
    assert runner.compute_ranges(50, 100) == [(0, 49)]
    assert runner.compute_ranges(3, 1) == [(0, 0), (1, 1), (2, 2)]
    assert runner.compute_ranges(0, 100) == []
    assert runner.compute_ranges(10, 0) == []


def test_range_label():
    assert runner.range_label(0, 99) == "p0001-0100"
    assert runner.range_label(200, 249) == "p0201-0250"


def test_assemble_chunks(tmp_path):
    stem = "manual"
    chunks = []
    for n, label in enumerate(["p0001-0100", "p0101-0200"], start=1):
        out_dir = tmp_path / f"run{n}"
        src = out_dir / stem
        src.mkdir(parents=True)
        (src / f"{stem}.md").write_text(f"# part {n}", encoding="utf-8")
        (src / f"img{n}.png").write_bytes(b"png")
        chunks.append((out_dir, label))
    dest = tmp_path / "dest"
    produced = runner.assemble_chunks(chunks, dest, stem)
    assert [p.name for p in produced] == [
        "manual_p0001-0100.md",
        "manual_p0101-0200.md",
    ]
    assert (dest / "img1.png").is_file()
    assert (dest / "img2.png").is_file()
    assert (dest / "manual_p0001-0100.md").read_text(encoding="utf-8") == "# part 1"
