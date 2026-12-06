"""Command line: price-transparency report | flags | spread | compare | shoppable | demo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from price_transparency import __version__
from price_transparency.analysis import Analysis, analyze
from price_transparency.demo import SEED, write_demo
from price_transparency.html_report import to_html
from price_transparency.loader import InputError, load_datasets, load_policy
from price_transparency.quality import RULES
from price_transparency.reports import (
    compare_csv,
    flag_dict,
    flags_csv,
    flags_text,
    shoppable_csv,
    spread_csv,
    to_json,
    to_text,
)


def _write(text: str, out: str | None) -> None:
    if out:
        Path(out).write_bytes(text.encode("utf-8"))
    else:
        sys.stdout.write(text)


def _analysis(args: argparse.Namespace) -> Analysis:
    datasets = load_datasets(args.path)
    names = [d.name for d in datasets]
    if len(set(names)) != len(names):
        raise InputError("two files share the same name (ignoring .csv or .json); rename one")
    policy = load_policy(args.path, args.policy)
    return analyze(datasets, policy)


def cmd_report(args: argparse.Namespace) -> int:
    an = _analysis(args)
    text = {
        "json": lambda: to_json(an),
        "csv": lambda: spread_csv(an),
        "html": lambda: to_html(an),
        "text": lambda: to_text(an, args.limit or None),
    }[args.format]()
    _write(text, args.out)
    return 0


def cmd_flags(args: argparse.Namespace) -> int:
    an = _analysis(args)
    flags = [f for f in an.flags if not args.rule or f.rule == args.rule.upper()]
    if args.format == "csv":
        text = flags_csv(flags)
    elif args.format == "json":
        text = json.dumps([flag_dict(f) for f in flags], indent=2) + "\n"
    else:
        text = flags_text(flags)
    _write(text, args.out)
    return 0


def cmd_spread(args: argparse.Namespace) -> int:
    _write(spread_csv(_analysis(args)), args.out)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    an = _analysis(args)
    if len(an.names) < 2:
        raise InputError("compare needs at least two hospital files in the folder")
    _write(compare_csv(an), args.out)
    return 0


def cmd_shoppable(args: argparse.Namespace) -> int:
    _write(shoppable_csv(_analysis(args)), args.out)
    return 0


def write_outputs(data_dir: Path, out_dir: Path) -> list[Path]:
    """Analyze data_dir and write every report format into out_dir."""
    an = analyze(load_datasets(data_dir), load_policy(data_dir))
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "report.txt": to_text(an),
        "report.json": to_json(an),
        "spread.csv": spread_csv(an),
        "compare.csv": compare_csv(an),
        "shoppable.csv": shoppable_csv(an),
        "flags.csv": flags_csv(an.flags),
        "report.html": to_html(an),
    }
    paths = []
    for name, text in files.items():
        p = out_dir / name
        p.write_bytes(text.encode("utf-8"))
        paths.append(p)
    return paths


def cmd_demo(args: argparse.Namespace) -> int:
    out = Path(args.out_dir)
    if out.exists() and any(out.iterdir()) and not args.force:
        print(f"error: {out.name} is not empty (use --force to overwrite)", file=sys.stderr)
        return 2
    inputs = write_demo(out, args.seed)
    outputs = write_outputs(out, out / "out")
    print(f"Wrote {len(inputs)} input files and {len(outputs)} reports of synthetic data "
          f"(no real hospital). Try: price-transparency report {args.out_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="price-transparency",
        description="Validate and compare hospital standard-charge files (CSV tall, CSV wide, "
                    "JSON) in the CMS template V3.0.0 or V2.x layout. Flags are for review; "
                    "this tool does not certify CMS compliance.",
    )
    p.add_argument("--version", action="version", version=f"price-transparency {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def data_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("path", help="a .csv or .json price file, or a folder of them "
                        "(policy.toml optional)")
        sp.add_argument("--policy", help="policy TOML (default: policy.toml beside the files)")
        sp.add_argument("-o", "--out", help="write to this file instead of stdout")

    r = sub.add_parser("report", help="flags, price spread, comparison and shoppable view")
    data_args(r)
    r.add_argument("--format", choices=("text", "json", "csv", "html"), default="text")
    r.add_argument("--limit", type=int, default=12,
                   help="text format: list at most N rows per table (default 12, 0 = all)")
    r.set_defaults(func=cmd_report)

    f = sub.add_parser("flags", help="validation flags only")
    data_args(f)
    f.add_argument("--format", choices=("text", "csv", "json"), default="text")
    f.add_argument("--rule", help=f"only this rule ({next(iter(RULES))} to "
                   f"{next(reversed(RULES))})")
    f.set_defaults(func=cmd_flags)

    s = sub.add_parser("spread", help="per-code price spread CSV")
    data_args(s)
    s.set_defaults(func=cmd_spread)

    c = sub.add_parser("compare", help="shared-code comparison CSV (two or more files)")
    data_args(c)
    c.set_defaults(func=cmd_compare)

    h = sub.add_parser("shoppable", help="illustrative shoppable-services CSV")
    data_args(h)
    h.set_defaults(func=cmd_shoppable)

    d = sub.add_parser("demo", help="write the synthetic price files and every report")
    d.add_argument("out_dir")
    d.add_argument("--seed", type=int, default=SEED)
    d.add_argument("--force", action="store_true", help="write into a non-empty folder")
    d.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
