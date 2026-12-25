"""Command-line interface for lean-lakefile-lint."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

from . import __version__
from .checks import lint_project
from .reporters import format_lint_result, format_rule_explanation, format_rules_list
from .rules import get_rule, list_rules


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="lean-lakefile-lint",
        description="Lint Lean 4 Lake project configurations (lakefile.toml, lakefile.lean, lean-toolchain, lake-manifest.json).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # lint
    lint_parser = subparsers.add_parser(
        "lint",
        help="Lint a Lean 4 Lake project directory.",
    )
    lint_parser.add_argument("project_dir", help="Path to the Lean 4 project directory.")
    lint_parser.add_argument(
        "--profile",
        choices=("default", "strict", "palomar"),
        default="default",
        help="Lint profile to apply (default: default).",
    )
    lint_parser.add_argument(
        "--ignore",
        action="append",
        default=None,
        help="Rule IDs to ignore (repeatable or comma-separated, e.g. LLL003,LLL012).",
    )
    lint_parser.add_argument(
        "--fail-on",
        choices=("error", "warning", "info", "none"),
        default="error",
        help="Minimum severity level that causes a non-zero exit code (default: error).",
    )
    lint_parser.add_argument(
        "--format",
        choices=("text", "json", "markdown", "sarif"),
        default="text",
        help="Output format (default: text).",
    )

    # explain
    explain_parser = subparsers.add_parser(
        "explain",
        help="Show detailed documentation and remediation for a rule ID.",
    )
    explain_parser.add_argument("rule_id", help="Rule identifier, e.g. LLL009.")

    # rules
    rules_parser = subparsers.add_parser(
        "rules",
        help="List all supported lint rules.",
    )
    rules_parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="Output format (default: text).",
    )

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for the lean-lakefile-lint CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "lint":
        target = Path(args.project_dir)
        if not target.exists():
            print(f"Error: path does not exist: {args.project_dir}", file=sys.stderr)
            return 2
        if not target.is_dir():
            print(f"Error: path is not a directory: {args.project_dir}", file=sys.stderr)
            return 2

        result = lint_project(
            target,
            profile=args.profile,
            ignore=args.ignore,
            fail_on=args.fail_on,
        )
        sys.stdout.write(format_lint_result(result, fmt=args.format))
        return 1 if result.status == "fail" else 0

    if args.command == "explain":
        rule = get_rule(args.rule_id)
        if rule is None:
            print(f"Error: unknown rule ID: {args.rule_id}", file=sys.stderr)
            return 2
        sys.stdout.write(format_rule_explanation(rule))
        return 0

    if args.command == "rules":
        sys.stdout.write(format_rules_list(list_rules(), fmt=args.format))
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
