"""Unit tests for reporters (text, JSON, Markdown, SARIF) and CLI commands."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from lean_lakefile_lint.cli import main


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


class TestReportersAndCLI(unittest.TestCase):
    def _make_project_with_issues(self, root: Path) -> None:
        (root / "lean-toolchain").write_text("leanprover/lean4:v4.15.0-rc1\n", encoding="utf-8")
        (root / "lakefile.toml").write_text(
            'name = "demo"\n'
            'defaultTargets = ["MissingTarget"]\n'
            '[[lean_lib]]\nname = "Demo"\n',
            encoding="utf-8",
        )
        (root / "Demo.lean").write_text("def x : Nat := 1\n", encoding="utf-8")

    def test_lint_cli_text_and_exit_code_1_on_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_project_with_issues(root)
            rc, out, _ = _run_cli(["lint", str(root)])
            self.assertEqual(rc, 1)
            self.assertIn("LLL008", out)
            self.assertIn("FAIL", out)

    def test_lint_cli_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_project_with_issues(root)
            rc, out, _ = _run_cli(["lint", str(root), "--format", "json", "--fail-on", "none"])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(data["status"], "pass")
            self.assertEqual(data["counts"]["errors"], 1)
            self.assertEqual(data["counts"]["warnings"], 1)

    def test_lint_cli_markdown_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_project_with_issues(root)
            rc, out, _ = _run_cli(["lint", str(root), "--format", "markdown", "--fail-on", "none"])
            self.assertEqual(rc, 0)
            self.assertIn("# Lean Lakefile Lint Report", out)
            self.assertIn("| Location | Severity | Rule | Message |", out)
            self.assertIn("`LLL008`", out)

    def test_lint_cli_sarif_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_project_with_issues(root)
            rc, out, _ = _run_cli(["lint", str(root), "--format", "sarif", "--fail-on", "none"])
            self.assertEqual(rc, 0)
            sarif = json.loads(out)
            self.assertEqual(sarif["version"], "2.1.0")
            run = sarif["runs"][0]
            self.assertEqual(run["tool"]["driver"]["name"], "lean-lakefile-lint")
            rule_ids = {r["ruleId"] for r in run["results"]}
            self.assertEqual(rule_ids, {"LLL003", "LLL008"})

    def test_lint_cli_nonexistent_and_file_paths_return_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc_missing, _, err = _run_cli(["lint", str(Path(tmp) / "nope")])
            self.assertEqual(rc_missing, 2)
            self.assertIn("does not exist", err)

            f = Path(tmp) / "not_a_dir.txt"
            f.write_text("hi", encoding="utf-8")
            rc_file, _, err2 = _run_cli(["lint", str(f)])
            self.assertEqual(rc_file, 2)
            self.assertIn("not a directory", err2)

    def test_rules_subcommand_all_formats(self) -> None:
        rc_t, out_t, _ = _run_cli(["rules", "--format", "text"])
        self.assertEqual(rc_t, 0)
        self.assertIn("LLL001", out_t)
        self.assertIn("LLL020", out_t)

        rc_j, out_j, _ = _run_cli(["rules", "--format", "json"])
        self.assertEqual(rc_j, 0)
        rules_json = json.loads(out_j)
        self.assertGreaterEqual(len(rules_json), 20)

        rc_m, out_m, _ = _run_cli(["rules", "--format", "markdown"])
        self.assertEqual(rc_m, 0)
        self.assertIn("| Rule | Severity | Profiles | Summary |", out_m)

    def test_explain_subcommand_valid_and_unknown(self) -> None:
        rc_ok, out_ok, _ = _run_cli(["explain", "lll018"])
        self.assertEqual(rc_ok, 0)
        self.assertIn("LLL018", out_ok)
        self.assertIn("v4.35.0-rc2", out_ok)

        rc_bad, _, err_bad = _run_cli(["explain", "LLL999"])
        self.assertEqual(rc_bad, 2)
        self.assertIn("unknown rule ID", err_bad)

    def test_version_flag(self) -> None:
        out = io.StringIO()
        with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stdout(out):
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("0.1.0", out.getvalue())


if __name__ == "__main__":
    unittest.main()
