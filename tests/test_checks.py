"""Unit tests for all lint rules (LLL001-LLL022) and profiles."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from lean_lakefile_lint.checks import lint_project, parse_lean_version


def _write(root: Path, rel: str, content: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def _make_clean_toml_project(root: Path) -> None:
    _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
    _write(
        root,
        "lakefile.toml",
        'name = "clean_pkg"\n'
        'defaultTargets = ["CleanLib"]\n'
        "\n"
        "[[lean_lib]]\n"
        'name = "CleanLib"\n',
    )
    _write(root, "CleanLib.lean", "def hello : Nat := 1\n")


class TestLintChecks(unittest.TestCase):
    def test_clean_toml_project_passes_with_zero_findings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            res = lint_project(root)
            self.assertEqual(res.findings, [])
            self.assertEqual(res.status, "pass")

    def test_lll001_missing_lean_toolchain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            (root / "lean-toolchain").unlink()
            res = lint_project(root)
            self.assertIn("LLL001", [f.rule_id for f in res.findings])
            self.assertEqual(res.status, "fail")

    def test_lll002_invalid_lean_toolchain_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            _write(root, "lean-toolchain", "v4.14.0\n")
            res = lint_project(root)
            self.assertIn("LLL002", [f.rule_id for f in res.findings])

    def test_lll003_nightly_and_rc_toolchain_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            _write(root, "lean-toolchain", "leanprover/lean4:nightly-2026-01-01\n")
            res = lint_project(root)
            self.assertEqual([f.rule_id for f in res.findings], ["LLL003"])
            self.assertEqual(res.findings[0].severity, "warning")

            _write(root, "lean-toolchain", "leanprover/lean4:v4.15.0-rc1\n")
            res_rc = lint_project(root)
            self.assertEqual([f.rule_id for f in res_rc.findings], ["LLL003"])

    def test_lll004_missing_lakefile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
            res = lint_project(root)
            self.assertIn("LLL004", [f.rule_id for f in res.findings])

    def test_lll005_conflicting_lakefiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            _write(root, "lakefile.lean", "import Lake\nopen Lake DSL\nlean_lib CleanLib\n")
            res = lint_project(root)
            self.assertIn("LLL005", [f.rule_id for f in res.findings])

    def test_lll006_missing_name_and_invalid_toml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            _write(root, "lakefile.toml", '[[lean_lib]]\nname = "CleanLib"\n')
            res = lint_project(root)
            self.assertIn("LLL006", [f.rule_id for f in res.findings])

            _write(root, "lakefile.toml", "[[broken\n")
            res_bad = lint_project(root)
            self.assertIn("LLL006", [f.rule_id for f in res_bad.findings])

    def test_lll007_duplicate_lib_exe_require(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
            _write(root, "A.lean", "def a := 1\n")
            _write(root, "Main.lean", "def main : IO Unit := pure ()\n")
            _write(
                root,
                "lakefile.toml",
                'name = "dup_pkg"\n'
                '[[lean_lib]]\nname = "A"\n'
                '[[lean_lib]]\nname = "A"\n'
                '[[lean_exe]]\nname = "cli"\nroot = "Main"\n'
                '[[lean_exe]]\nname = "cli"\nroot = "Main"\n'
                '[[require]]\nname = "dep"\ngit = "https://example.com/dep"\nrev = "v1.0.0"\n'
                '[[require]]\nname = "dep"\ngit = "https://example.com/dep"\nrev = "v1.0.0"\n',
            )
            res = lint_project(root)
            lll007 = [f for f in res.findings if f.rule_id == "LLL007"]
            self.assertEqual(len(lll007), 3)

    def test_lll008_undefined_default_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            _write(
                root,
                "lakefile.toml",
                'name = "pkg"\n'
                'defaultTargets = ["CleanLib", "GhostTarget"]\n'
                '[[lean_lib]]\nname = "CleanLib"\n',
            )
            res = lint_project(root)
            self.assertIn("LLL008", [f.rule_id for f in res.findings])

    def test_lll009_lll010_lll011_require_checks_and_strict_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
            _write(root, "CleanLib.lean", "def x := 1\n")
            _write(root, ".gitignore", ".lake/\n")
            _write(
                root,
                "lakefile.toml",
                'name = "req_pkg"\n'
                '[[lean_lib]]\nname = "CleanLib"\n'
                '[[require]]\nname = "unpinned"\ngit = "https://example.com/u"\n'
                '[[require]]\nname = "branch_pin"\ngit = "https://example.com/b"\nrev = "main"\n'
                '[[require]]\nname = "insecure"\ngit = "http://example.com/i"\nrev = "v1.0.0"\n',
            )
            res_default = lint_project(root, profile="default")
            by_id = {f.rule_id: f.severity for f in res_default.findings}
            self.assertEqual(by_id["LLL009"], "warning")
            self.assertEqual(by_id["LLL010"], "warning")
            self.assertEqual(by_id["LLL011"], "error")

            res_strict = lint_project(root, profile="strict")
            by_id_strict = {f.rule_id: f.severity for f in res_strict.findings}
            self.assertEqual(by_id_strict["LLL009"], "error")
            self.assertEqual(by_id_strict["LLL010"], "error")

    def test_lll012_missing_target_source_and_srcdir_support(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
            _write(
                root,
                "lakefile.toml",
                'name = "src_pkg"\n'
                'srcDir = "src"\n'
                '[[lean_lib]]\nname = "PresentLib"\n'
                '[[lean_lib]]\nname = "MissingLib"\n',
            )
            _write(root, "src/PresentLib/Core.lean", "def ok := 1\n")
            res = lint_project(root)
            lll012 = [f for f in res.findings if f.rule_id == "LLL012"]
            self.assertEqual(len(lll012), 1)
            self.assertIn("MissingLib", lll012[0].message)

    def test_manifest_rules_lll013_through_lll016_and_lll021(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
            _write(root, "CleanLib.lean", "def x := 1\n")
            _write(
                root,
                "lakefile.toml",
                'name = "m_pkg"\n'
                '[[lean_lib]]\nname = "CleanLib"\n'
                '[[require]]\nname = "dep_a"\ngit = "https://example.com/a"\nrev = "v1.0.0"\n'
                '[[require]]\nname = "dep_missing"\ngit = "https://example.com/m"\nrev = "v1.0.0"\n',
            )
            # Invalid JSON -> LLL013
            _write(root, "lake-manifest.json", "{not valid json")
            res_bad = lint_project(root)
            self.assertIn("LLL013", [f.rule_id for f in res_bad.findings])

            # Valid JSON with missing dirs, duplicate pkg, non-SHA rev, missing require
            manifest = {
                "version": "1.1.0",
                "packages": [
                    {"name": "dep_a", "type": "git", "rev": "not-a-sha"},
                    {"name": "dep_a", "type": "git", "rev": "a" * 40},
                ],
            }
            _write(root, "lake-manifest.json", json.dumps(manifest))
            res = lint_project(root)
            ids = {f.rule_id for f in res.findings}
            self.assertIn("LLL014", ids)
            self.assertIn("LLL015", ids)
            self.assertIn("LLL016", ids)
            self.assertIn("LLL021", ids)

    def test_lakefile_lean_regex_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.14.0\n")
            _write(
                root,
                "lakefile.lean",
                "import Lake\n"
                "open Lake DSL\n"
                '-- require commented from git "http://ignored.example/x"\n'
                'require unpinned from git "https://example.com/u"\n'
                'require badurl from git "http://example.com/i" @ "master"\n',
            )
            res = lint_project(root)
            ids = {f.rule_id for f in res.findings}
            self.assertIn("LLL009", ids)
            self.assertIn("LLL010", ids)
            self.assertIn("LLL011", ids)
            self.assertIn("LLL022", ids)

    def test_palomar_profile_catches_missing_requirements(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)  # v4.14.0, no Challenge/Solution, no comparator.json, no .gitignore
            res = lint_project(root, profile="palomar")
            ids = {f.rule_id for f in res.findings}
            self.assertIn("LLL017", ids)
            self.assertIn("LLL018", ids)
            self.assertIn("LLL019", ids)
            self.assertIn("LLL020", ids)
            self.assertEqual(res.status, "fail")

    def test_palomar_profile_passes_when_compliant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.35.0-rc2\n")
            _write(
                root,
                "lakefile.toml",
                'name = "palomar_prob"\n'
                'defaultTargets = ["Challenge", "Solution"]\n'
                '[[lean_lib]]\nname = "Challenge"\n'
                '[[lean_lib]]\nname = "Solution"\n',
            )
            _write(root, "Challenge.lean", "def stmt : Prop := True\n")
            _write(root, "Solution.lean", "theorem sol : True := trivial\n")
            _write(root, "comparator.json", '{"theorem": "sol"}\n')
            _write(root, ".gitignore", ".lake/\n")
            res = lint_project(root, profile="palomar", ignore=["LLL003"])
            self.assertEqual(res.findings, [])
            self.assertEqual(res.status, "pass")

    def test_parse_lean_version_ordering(self) -> None:
        v_rc1 = parse_lean_version("v4.35.0-rc1")
        v_rc2 = parse_lean_version("v4.35.0-rc2")
        v_rel = parse_lean_version("v4.35.0")
        v_next = parse_lean_version("v4.36.0-rc1")
        self.assertIsNotNone(v_rc1)
        self.assertLess(v_rc1, v_rc2)
        self.assertLess(v_rc2, v_rel)
        self.assertLess(v_rel, v_next)
        self.assertIsNone(parse_lean_version("nightly-2026-01-01"))

    def test_ignore_and_fail_on_thresholds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_clean_toml_project(root)
            _write(root, "lean-toolchain", "leanprover/lean4:v4.15.0-rc1\n")  # LLL003 warning

            res_warn_pass = lint_project(root, fail_on="error")
            self.assertEqual(res_warn_pass.status, "pass")

            res_warn_fail = lint_project(root, fail_on="warning")
            self.assertEqual(res_warn_fail.status, "fail")

            res_none = lint_project(root, fail_on="none")
            self.assertEqual(res_none.status, "pass")

            res_ignored = lint_project(root, ignore=["lll003"], fail_on="warning")
            self.assertEqual(res_ignored.findings, [])
            self.assertEqual(res_ignored.status, "pass")


if __name__ == "__main__":
    unittest.main()
