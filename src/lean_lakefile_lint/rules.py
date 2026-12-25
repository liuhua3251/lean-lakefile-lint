"""Rule catalog for lean-lakefile-lint (LLL001-LLL022)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Rule:
    """Metadata and documentation for a single lint rule."""

    rule_id: str
    name: str
    default_severity: str  # "error", "warning", "info"
    profiles: Tuple[str, ...]
    summary: str
    description: str
    remediation: str


_RULE_LIST: Tuple[Rule, ...] = (
    Rule(
        rule_id="LLL001",
        name="missing-lean-toolchain",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Missing lean-toolchain file.",
        description="Every Lean 4 Lake project should include a lean-toolchain file so elan selects the exact compiler version.",
        remediation="Add a lean-toolchain file containing e.g. `leanprover/lean4:v4.14.0`.",
    ),
    Rule(
        rule_id="LLL002",
        name="invalid-lean-toolchain-format",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Invalid lean-toolchain format (expected `org/repo:tag`).",
        description="The lean-toolchain file must contain a single non-empty line in `org/repo:tag` format (for example `leanprover/lean4:v4.14.0`).",
        remediation="Update lean-toolchain to a single line matching `org/repo:tag` with no extra whitespace or lines.",
    ),
    Rule(
        rule_id="LLL003",
        name="unstable-lean-toolchain",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="lean-toolchain points to a nightly or release-candidate tag.",
        description="Using a `nightly` or `-rc` toolchain can introduce breaking compiler changes across builds.",
        remediation="Pin lean-toolchain to a stable release tag (e.g. `leanprover/lean4:v4.14.0`) or explicitly ignore LLL003 if pre-release is intentional.",
    ),
    Rule(
        rule_id="LLL004",
        name="missing-lakefile",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Missing Lake configuration (neither lakefile.toml nor lakefile.lean found).",
        description="Lake requires either `lakefile.toml` or `lakefile.lean` in the project root.",
        remediation="Create a `lakefile.toml` (recommended for Lean 4) in the project root.",
    ),
    Rule(
        rule_id="LLL005",
        name="conflicting-lakefiles",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Both lakefile.toml and lakefile.lean exist in the project root.",
        description="Having both `lakefile.toml` and `lakefile.lean` causes ambiguity and configuration drift.",
        remediation="Remove the obsolete file and keep a single canonical Lake configuration.",
    ),
    Rule(
        rule_id="LLL006",
        name="invalid-or-missing-package-name",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="lakefile.toml is invalid TOML or missing top-level `name`.",
        description="A valid `lakefile.toml` must parse cleanly and declare a non-empty string `name` at top level.",
        remediation="Fix TOML syntax errors and set `name = \"my_package\"` at the top of lakefile.toml.",
    ),
    Rule(
        rule_id="LLL007",
        name="duplicate-lakefile-entry",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Duplicate name in [[lean_lib]], [[lean_exe]], or [[require]].",
        description="Each `[[lean_lib]]`, `[[lean_exe]]`, and `[[require]]` entry must have a unique name.",
        remediation="Remove or rename the duplicate declaration in lakefile.toml.",
    ),
    Rule(
        rule_id="LLL008",
        name="undefined-default-target",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="defaultTargets references an undefined lean_lib or lean_exe target.",
        description="Every target listed in `defaultTargets` must match a declared `[[lean_lib]]` or `[[lean_exe]]` name.",
        remediation="Fix the typo in `defaultTargets` or add the missing `[[lean_lib]]` / `[[lean_exe]]` section.",
    ),
    Rule(
        rule_id="LLL009",
        name="unpinned-git-require",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="Git dependency in require is missing an explicit `rev`.",
        description="Unpinned git dependencies break build reproducibility. Upgraded to error in `--profile strict`.",
        remediation="Specify an explicit tag or commit SHA via `rev = \"...\"` (or `@ \"...\"` in lakefile.lean).",
    ),
    Rule(
        rule_id="LLL010",
        name="mutable-branch-pin",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="Git dependency pins a mutable branch (`main`, `master`, or `HEAD`).",
        description="Pinning a moving branch name does not guarantee reproducible builds. Upgraded to error in `--profile strict`.",
        remediation="Pin `rev` to an immutable release tag or 40-character commit SHA.",
    ),
    Rule(
        rule_id="LLL011",
        name="insecure-http-git-url",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Git dependency uses an insecure `http://` URL.",
        description="Plaintext HTTP git URLs are vulnerable to tampering and often blocked in CI environments.",
        remediation="Switch the dependency URL from `http://` to `https://`.",
    ),
    Rule(
        rule_id="LLL012",
        name="missing-target-source",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="Declared lean_lib or lean_exe root source file/directory does not exist.",
        description="Each declared `lean_lib` or `lean_exe` root should resolve to an existing `.lean` file or module directory under `srcDir`.",
        remediation="Create the expected `.lean` file/directory or set `srcDir`/`root`/`roots` accurately.",
    ),
    Rule(
        rule_id="LLL013",
        name="invalid-lake-manifest-json",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="lake-manifest.json is not valid JSON or not a JSON object.",
        description="Lake reads `lake-manifest.json` as a JSON object; malformed JSON breaks dependency resolution.",
        remediation="Regenerate `lake-manifest.json` with `lake update` or fix the JSON syntax error.",
    ),
    Rule(
        rule_id="LLL014",
        name="missing-manifest-dirs",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="lake-manifest.json is missing `packagesDir` or `lakeDir`.",
        description="Standard Lake manifests record `packagesDir` and `lakeDir` metadata fields.",
        remediation="Ensure `packagesDir` and `lakeDir` are present (e.g. via `lake update`).",
    ),
    Rule(
        rule_id="LLL015",
        name="duplicate-manifest-package",
        default_severity="error",
        profiles=("default", "strict", "palomar"),
        summary="Duplicate package name in lake-manifest.json.",
        description="The `packages` list in `lake-manifest.json` must not contain duplicate entries with the same `name`.",
        remediation="Deduplicate the `packages` array or regenerate the manifest with `lake update`.",
    ),
    Rule(
        rule_id="LLL016",
        name="manifest-non-sha-rev",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="Git package in lake-manifest.json has a non-SHA `rev`.",
        description="Resolved git entries in `lake-manifest.json` should record a 40-character hexadecimal commit SHA in `rev`.",
        remediation="Run `lake update` to record exact commit SHAs in `lake-manifest.json`.",
    ),
    Rule(
        rule_id="LLL017",
        name="palomar-missing-challenge-solution",
        default_severity="error",
        profiles=("palomar",),
        summary="Palomar profile requires both `Challenge` and `Solution` lean_lib targets.",
        description="Palomar benchmark repositories must declare both `Challenge` and `Solution` Lean libraries.",
        remediation="Declare `[[lean_lib]] name = \"Challenge\"` and `[[lean_lib]] name = \"Solution\"` in lakefile.toml.",
    ),
    Rule(
        rule_id="LLL018",
        name="palomar-toolchain-too-old",
        default_severity="error",
        profiles=("palomar",),
        summary="Palomar profile requires lean-toolchain >= v4.35.0-rc2.",
        description="Palomar evaluation requires a Lean 4 toolchain version of at least `v4.35.0-rc2`.",
        remediation="Update `lean-toolchain` to `leanprover/lean4:v4.35.0-rc2` or newer.",
    ),
    Rule(
        rule_id="LLL019",
        name="palomar-missing-or-invalid-comparator",
        default_severity="error",
        profiles=("palomar",),
        summary="Palomar profile requires a valid `comparator.json` in the project root.",
        description="Palomar repositories must include a valid JSON `comparator.json` file.",
        remediation="Add a valid `comparator.json` file to the project root.",
    ),
    Rule(
        rule_id="LLL020",
        name="gitignore-missing-lake",
        default_severity="warning",
        profiles=("strict", "palomar"),
        summary=".gitignore is missing or does not ignore `.lake`.",
        description="Build artifacts under `.lake/` should be excluded from version control.",
        remediation="Add `.lake` (or `.lake/`) to `.gitignore` in the project root.",
    ),
    Rule(
        rule_id="LLL021",
        name="require-missing-from-manifest",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="Dependency declared in lakefile.toml is missing from lake-manifest.json.",
        description="When `lake-manifest.json` is present, every `[[require]]` package in `lakefile.toml` should appear in `packages`.",
        remediation="Run `lake update` so `lake-manifest.json` stays in sync with `lakefile.toml`.",
    ),
    Rule(
        rule_id="LLL022",
        name="lakefile-lean-missing-targets",
        default_severity="warning",
        profiles=("default", "strict", "palomar"),
        summary="lakefile.lean declares no lean_lib or lean_exe targets.",
        description="A Lake project normally declares at least one `lean_lib` or `lean_exe` target.",
        remediation="Add a `lean_lib` or `lean_exe` declaration to `lakefile.lean`.",
    ),
)

RULES: Dict[str, Rule] = {rule.rule_id: rule for rule in _RULE_LIST}


def get_rule(rule_id: str) -> Optional[Rule]:
    """Look up a rule by ID (case-insensitive)."""
    return RULES.get(rule_id.strip().upper())


def list_rules() -> List[Rule]:
    """Return all rules ordered by rule ID."""
    return list(_RULE_LIST)
