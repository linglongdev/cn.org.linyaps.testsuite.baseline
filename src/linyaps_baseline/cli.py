from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable

from . import __version__
from .checks import REGISTRY
from .models import CheckResult, worst_status


_STATUS_COLORS = {
    "fail": "\033[31m",
    "warn": "\033[33m",
    "pass": "\033[92m",
    "info": "\033[36m",
}
_BOLD = "\033[1m"
_RESET = "\033[0m"


def _parse_args(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="linyaps-baseline",
        description="Run baseline checks inside a Linyaps container.",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format",
    )
    parser.add_argument(
        "--check",
        action="append",
        choices=sorted(REGISTRY),
        help="run only the selected check; can be provided multiple times",
    )
    parser.add_argument(
        "--list-checks",
        action="store_true",
        help="list available checks and exit",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser.parse_args(list(argv))


def _format_status_line(status: str, text: str, *, color: bool, bold: bool = False) -> str:
    if not color:
        return text

    status_color = _STATUS_COLORS.get(status.lower())
    if status_color is None:
        return text
    style = f"{_BOLD if bold else ''}{status_color}"
    return f"{style}{text}{_RESET}"


def _format_result_line(result: CheckResult, *, color: bool) -> str:
    line = f"[{result.status.upper()}] {result.name}: {result.summary}"
    if not color:
        return line

    status_color = _STATUS_COLORS.get(result.status.lower())
    if status_color is None:
        return line
    return f"{status_color}{line}{_RESET}"


def _run_checks(names: list[str]) -> list[CheckResult]:
    results = []
    for name in names:
        try:
            results.append(REGISTRY[name]())
        except Exception as exc:  # noqa: BLE001 - checks must report failures cleanly.
            results.append(
                CheckResult(
                    name=name,
                    status="fail",
                    summary=f"Check crashed: {exc}",
                    details={"exception": exc.__class__.__name__},
                )
            )
    return results


def _print_text(results: list[CheckResult]) -> None:
    color = sys.stdout.isatty()

    for result in results:
        print(_format_result_line(result, color=color))

    status = worst_status(results)
    status_text = _format_status_line(status, status.upper(), color=color, bold=True)
    print(f"\nOverall: {status_text}")


def _print_json(results: list[CheckResult]) -> None:
    payload = {
        "status": worst_status(results),
        "results": [result.to_dict() for result in results],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)

    if args.list_checks:
        for name in sorted(REGISTRY):
            print(name)
        return 0

    names = args.check or sorted(REGISTRY)
    results = _run_checks(names)

    if args.format == "json":
        _print_json(results)
    else:
        _print_text(results)

    return 1 if any(result.status == "fail" for result in results) else 0
