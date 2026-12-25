"""Unit tests for toml_compat (explicitly testing the Python 3.9-3.10 fallback parser)."""

from __future__ import annotations

import unittest

from lean_lakefile_lint.toml_compat import TOMLDecodeError, load_fallback, loads


class TestTomlCompat(unittest.TestCase):
    def test_fallback_scalars_and_comments(self) -> None:
        src = """
# Leading comment
name = "my_pkg" # inline comment
literal = 'raw\\path#not_a_comment'
enabled = true
disabled = false
count = 1_000
offset = -42
"""
        data = load_fallback(src)
        self.assertEqual(data["name"], "my_pkg")
        self.assertEqual(data["literal"], "raw\\path#not_a_comment")
        self.assertIs(data["enabled"], True)
        self.assertIs(data["disabled"], False)
        self.assertEqual(data["count"], 1000)
        self.assertEqual(data["offset"], -42)

    def test_fallback_basic_string_escapes(self) -> None:
        src = 'msg = "line1\\nline2\\t\\"quoted\\"\\\\end"\n'
        data = load_fallback(src)
        self.assertEqual(data["msg"], 'line1\nline2\t"quoted"\\end')

    def test_fallback_tables_and_nested_tables(self) -> None:
        src = """
name = "root"

[leanOptions]
autoImplicit = false
maxHeartbeats = 200000

[more.nested]
flag = true
"""
        data = load_fallback(src)
        self.assertEqual(data["leanOptions"]["autoImplicit"], False)
        self.assertEqual(data["leanOptions"]["maxHeartbeats"], 200000)
        self.assertEqual(data["more"]["nested"]["flag"], True)

    def test_fallback_array_of_tables(self) -> None:
        src = """
name = "demo"

[[lean_lib]]
name = "Challenge"
roots = ["Challenge"]

[[lean_lib]]
name = "Solution"

[[require]]
name = "mathlib"
git = "https://github.com/leanprover-community/mathlib4.git"
rev = "v4.14.0"
"""
        data = load_fallback(src)
        self.assertEqual(len(data["lean_lib"]), 2)
        self.assertEqual(data["lean_lib"][0]["name"], "Challenge")
        self.assertEqual(data["lean_lib"][0]["roots"], ["Challenge"])
        self.assertEqual(data["lean_lib"][1]["name"], "Solution")
        self.assertEqual(data["require"][0]["rev"], "v4.14.0")

    def test_fallback_multiline_arrays_and_inline_tables(self) -> None:
        src = """
defaultTargets = [
  "LibA", # comment inside array
  "LibB",
]
items = [
  { name = "a", count = 1, ok = true },
  { name = "b", count = 2, ok = false },
]
"""
        data = load_fallback(src)
        self.assertEqual(data["defaultTargets"], ["LibA", "LibB"])
        self.assertEqual(
            data["items"],
            [
                {"name": "a", "count": 1, "ok": True},
                {"name": "b", "count": 2, "ok": False},
            ],
        )

    def test_fallback_matches_stdlib_loads(self) -> None:
        sample = """
name = "full_sample"
version = "0.1.0"
defaultTargets = ["MainLib", "cli"]

[leanOptions]
pp.unicode.fun = true
relaxedAutoImplicit = false

[[require]]
name = "batteries"
git = "https://github.com/leanprover-community/batteries"
rev = "v4.14.0"

[[lean_lib]]
name = "MainLib"

[[lean_exe]]
name = "cli"
root = "Main"
"""
        self.assertEqual(load_fallback(sample), loads(sample))

    def test_fallback_rejects_unterminated_string(self) -> None:
        with self.assertRaises(TOMLDecodeError):
            load_fallback('name = "unterminated\n')

    def test_fallback_rejects_missing_equals(self) -> None:
        with self.assertRaises(TOMLDecodeError):
            load_fallback("name \"oops\"\n")

    def test_fallback_rejects_unterminated_array(self) -> None:
        with self.assertRaises(TOMLDecodeError):
            load_fallback('defaultTargets = ["A", "B"\n')

    def test_loads_raises_toml_decode_error_on_invalid_input(self) -> None:
        with self.assertRaises(TOMLDecodeError):
            loads("[[broken_header\n")


if __name__ == "__main__":
    unittest.main()
