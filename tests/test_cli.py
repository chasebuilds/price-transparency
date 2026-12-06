import csv
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from price_transparency import __version__
from price_transparency.cli import build_parser, main
from price_transparency.demo import PLANTED
from price_transparency.quality import RULES

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")


@pytest.fixture(scope="module")
def demo_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("cli") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", ["alder_valley.csv", "birchwood.csv", "cedar_point.json",
                                  "policy.toml"])
def test_demo_writes_inputs(demo_dir, name):
    assert (demo_dir / name).is_file()


@pytest.mark.parametrize("name", ["report.txt", "report.json", "spread.csv", "compare.csv",
                                  "shoppable.csv", "flags.csv", "report.html"])
def test_demo_writes_reports(demo_dir, name):
    assert (demo_dir / "out" / name).is_file()


def test_demo_message(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d")]) == 0
    out = capsys.readouterr().out
    assert "5 input files and 7 reports" in out and "no real hospital" in out


def test_demo_refuses_non_empty_dir(demo_dir, capsys):
    assert main(["demo", str(demo_dir)]) == 2
    assert "not empty" in capsys.readouterr().err


def test_demo_force(tmp_path):
    (tmp_path / "keep.txt").write_text("x")
    assert main(["demo", str(tmp_path), "--force"]) == 0
    assert (tmp_path / "keep.txt").exists()


def test_demo_seed_option(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert main(["demo", str(a), "--seed", "1"]) == 0 and main(["demo", str(b), "--seed", "2"]) == 0
    assert (a / "birchwood.csv").read_bytes() != (b / "birchwood.csv").read_bytes()


def test_report_text(demo_dir, capsys):
    assert main(["report", str(demo_dir)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("price-transparency report:") and "Flags by rule" in out


@pytest.mark.parametrize("fmt,marker", [("json", '"flags"'), ("csv", "hospital,code_type"),
                                        ("html", "<!doctype html>"), ("text", "Files")])
def test_report_formats(demo_dir, capsys, fmt, marker):
    assert main(["report", str(demo_dir), "--format", fmt]) == 0
    assert marker in capsys.readouterr().out


def test_report_to_file(demo_dir, tmp_path):
    out = tmp_path / "r.json"
    assert main(["report", str(demo_dir), "--format", "json", "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["hospitals"]


def test_report_limit_zero_lists_all(demo_dir, capsys):
    main(["report", str(demo_dir), "--limit", "0"])
    full = capsys.readouterr().out
    main(["report", str(demo_dir), "--limit", "3"])
    assert len(full) > len(capsys.readouterr().out)


def test_report_on_a_single_file(demo_dir, capsys):
    assert main(["report", str(demo_dir / "cedar_point.json")]) == 0
    out = capsys.readouterr().out
    assert "cedar_point" in out and "Hospital comparison" not in out


def test_flags_text_and_rule_filter(demo_dir, capsys):
    assert main(["flags", str(demo_dir), "--rule", "pt010"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 5 and all("PT010" in x for x in lines)


@pytest.mark.parametrize("rule", list(RULES))
def test_flags_csv_each_rule(demo_dir, capsys, rule):
    assert main(["flags", str(demo_dir), "--rule", rule, "--format", "csv"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert rows and {r["rule"] for r in rows} == {rule}


def test_flags_json(demo_dir, capsys):
    assert main(["flags", str(demo_dir), "--format", "json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == sum(PLANTED.values())


def test_flags_unknown_rule_is_empty(demo_dir, capsys):
    assert main(["flags", str(demo_dir), "--rule", "PT999"]) == 0
    assert capsys.readouterr().out == "No flags.\n"


def test_spread_compare_shoppable(demo_dir, capsys):
    for cmd, head in (("spread", "hospital,code_type"), ("compare", "code_type,code"),
                      ("shoppable", "code_type,code")):
        assert main([cmd, str(demo_dir)]) == 0
        assert capsys.readouterr().out.startswith(head)


def test_compare_needs_two_files(demo_dir, capsys):
    assert main(["compare", str(demo_dir / "birchwood.csv")]) == 2
    assert "at least two" in capsys.readouterr().err


def test_policy_option(demo_dir, tmp_path, capsys):
    pol = tmp_path / "p.toml"
    pol.write_text('[shoppable]\ncodes = ["CPT:99213"]\n', encoding="utf-8")
    assert main(["shoppable", str(demo_dir), "--policy", str(pol)]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert {r["code"] for r in rows} == {"99213"} and len(rows) == 4


def test_stricter_outlier_policy_changes_flags(demo_dir, tmp_path, capsys):
    pol = tmp_path / "p.toml"
    pol.write_text("[outliers]\nz_threshold = 100\n", encoding="utf-8")
    main(["flags", str(demo_dir), "--policy", str(pol), "--rule", "PT013"])
    assert capsys.readouterr().out == "No flags.\n"


@pytest.mark.parametrize("argv,needle", [
    (["report", "missing-folder"], "no such file"),
    (["flags", "nope.csv"], "no such file"),
    (["report", "x", "--policy", "nope.toml"], "no such"),
])
def test_bad_input_exits_2(capsys, argv, needle):
    assert main(argv) == 2
    assert needle in capsys.readouterr().err


def test_bad_policy_key_exits_2(demo_dir, tmp_path, capsys):
    pol = tmp_path / "p.toml"
    pol.write_text("typo = 1\n", encoding="utf-8")
    assert main(["report", str(demo_dir), "--policy", str(pol)]) == 2
    assert "unknown key" in capsys.readouterr().err


def test_empty_folder_exits_2(tmp_path, capsys):
    assert main(["report", str(tmp_path)]) == 2
    assert "no .csv or .json" in capsys.readouterr().err


def test_same_stem_files_are_rejected(tmp_path, demo_dir, capsys):
    (tmp_path / "a.csv").write_bytes((demo_dir / "birchwood.csv").read_bytes())
    (tmp_path / "a.json").write_bytes((demo_dir / "cedar_point.json").read_bytes())
    assert main(["report", str(tmp_path)]) == 2
    assert "same name" in capsys.readouterr().err


def test_broken_file_exits_2(tmp_path, capsys):
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert main(["report", str(tmp_path)]) == 2
    assert "bad.json" in capsys.readouterr().err


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["bogus"], ["report"], ["report", "x", "--format", "pdf"]])
def test_argparse_errors(argv):
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2


@pytest.mark.parametrize("cmd", ["report", "flags", "spread", "compare", "shoppable", "demo"])
def test_all_commands_have_help(cmd, capsys):
    with pytest.raises(SystemExit) as e:
        main([cmd, "--help"])
    assert e.value.code == 0 and "usage" in capsys.readouterr().out


def test_parser_commands():
    cmds = set(build_parser()._subparsers._group_actions[0].choices)
    assert cmds == {"report", "flags", "spread", "compare", "shoppable", "demo"}


def test_module_entry_point(demo_dir):
    env = dict(os.environ, PYTHONPATH=SRC, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-m", "price_transparency", "flags", str(demo_dir),
                        "--rule", "PT002"], capture_output=True, text=True, env=env, check=False)
    assert p.returncode == 0 and "PT002-001" in p.stdout


def test_output_files_use_lf_line_endings(demo_dir):
    for p in (demo_dir / "out").iterdir():
        assert b"\r" not in p.read_bytes(), p.name
