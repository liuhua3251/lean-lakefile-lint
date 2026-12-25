"""Lint checks for Lean 4 Lake project configurations."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .toml_compat import TOMLDecodeError, loads as loads_toml

_TOOLCHAIN_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+:[^\s:]+$")
_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-rc(\d+))?$")
_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_MUTABLE_REVS = {"main", "master", "head"}

_PALOMAR_MIN_VERSION = (4, 35, 0, 0, 2)  # v4.35.0-rc2

# Lightweight regexes for lakefile.lean
_LEAN_REQUIRE_GIT_RE = re.compile(
    r'^\s*require\s+([A-Za-z0-9_«».-]+)\s+from\s+git\s+"([^"]+)"(?:\s*@\s*"([^"]*)")?',
    re.MULTILINE,
)
_LEAN_TARGET_RE = re.compile(
    r'^\s*(?:@\[default_target\]\s+)?(?:lean_lib|lean_exe)\s+(?:«([^»]+)»|"([^"]+)"|([A-Za-z0-9_.-]+))',
    re.MULTILINE,
)
_LEAN_LIB_ONLY_RE = re.compile(
    r'^\s*(?:@\[default_target\]\s+)?lean_lib\s+(?:«([^»]+)»|"([^"]+)"|([A-Za-z0-9_.-]+))',
    re.MULTILINE,
)

SEVERITY_RANK: Dict[str, int] = {
    "error": 3,
    "warning": 2,
    "info": 1,
}


@dataclass(frozen=True)
class Finding:
    """A single lint diagnostic."""

    rule_id: str
    severity: str  # "error", "warning", "info"
    file: str
    message: str
    line: Optional[int] = None


@dataclass
class LintResult:
    """Aggregated lint result for a project directory."""

    project_dir: str
    profile: str
    findings: List[Finding]
    error_count: int
    warning_count: int
    info_count: int
    status: str  # "pass" or "fail"


def parse_lean_version(tag: str) -> Optional[Tuple[int, int, int, int, int]]:
    """Parse a Lean release tag like ``v4.35.0-rc2`` or ``v4.35.0`` into a comparable tuple.

    Stable releases have ``is_stable=1`` so ``v4.35.0-rc2 < v4.35.0``.
    Returns ``None`` for nightly or non-semver tags.
    """
    match = _SEMVER_RE.match(tag.strip())
    if not match:
        return None
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if match.group(4) is not None:
        return (major, minor, patch, 0, int(match.group(4)))
    return (major, minor, patch, 1, 0)


def normalize_ignores(ignores: Sequence[str] | None) -> Set[str]:
    """Normalize comma-separated or repeated ignore rule IDs."""
    result: Set[str] = set()
    if not ignores:
        return result
    for item in ignores:
        for part in item.split(","):
            cleaned = part.strip().upper()
            if cleaned:
                result.add(cleaned)
    return result


def should_fail(findings: Sequence[Finding], fail_on: str) -> bool:
    """Return True if any finding meets or exceeds ``fail_on`` threshold."""
    if fail_on == "none":
        return False
    threshold = SEVERITY_RANK[fail_on]
    return any(SEVERITY_RANK.get(f.severity, 0) >= threshold for f in findings)


def _line_of_offset(text: str, offset: int) -> int:
    return text[:offset].count("\n") + 1


def _strip_lean_comments(text: str) -> str:
    """Blank out Lean line/block comments while preserving newlines for line numbers."""
    out: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i : i + 2] == "/-":
            depth = 1
            out.append("  ")
            i += 2
            while i < n and depth > 0:
                if text[i : i + 2] == "/-":
                    depth += 1
                    out.append("  ")
                    i += 2
                elif text[i : i + 2] == "-/":
                    depth -= 1
                    out.append("  ")
                    i += 2
                elif text[i] == "\n":
                    out.append("\n")
                    i += 1
                else:
                    out.append(" ")
                    i += 1
        elif text[i : i + 2] == "--":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _target_source_exists(project_root: Path, src_dir: str, module_root: str) -> bool:
    base = project_root / src_dir if src_dir else project_root
    parts = [p for p in module_root.split(".") if p]
    if not parts:
        return False
    rel_dir = Path(*parts)
    lean_file = base / rel_dir.with_suffix(".lean")
    mod_dir = base / rel_dir
    return lean_file.is_file() or mod_dir.is_dir()


def _check_gitignore_lake(project_root: Path) -> Optional[Finding]:
    gitignore = project_root / ".gitignore"
    if not gitignore.is_file():
        return Finding(
            rule_id="LLL020",
            severity="warning",
            file=".gitignore",
            message=".gitignore is missing; `.lake` should be ignored.",
        )
    content = gitignore.read_text(encoding="utf-8", errors="replace")
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        cleaned = line.lstrip("/").rstrip("/")
        if cleaned in (".lake", ".lake/*", ".lake/**"):
            return None
    return Finding(
        rule_id="LLL020",
        severity="warning",
        file=".gitignore",
        message=".gitignore does not ignore `.lake`.",
    )


def lint_project(
    project_dir: Path,
    *,
    profile: str = "default",
    ignore: Sequence[str] | None = None,
    fail_on: str = "error",
) -> LintResult:
    """Run all applicable lint checks against a Lean 4 Lake project directory."""
    if profile not in ("default", "strict", "palomar"):
        raise ValueError(f"Unsupported profile: {profile}")
    if fail_on not in ("error", "warning", "info", "none"):
        raise ValueError(f"Unsupported fail_on threshold: {fail_on}")

    root = project_dir.resolve()
    if not root.exists():
        raise FileNotFoundError(f"Project directory does not exist: {project_dir}")
    if not root.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {project_dir}")

    findings: List[Finding] = []
    strict_pin_sev = "error" if profile == "strict" else "warning"

    # ------------------------------------------------------------------
    # LLL001-LLL003, LLL018: lean-toolchain
    # ------------------------------------------------------------------
    toolchain_path = root / "lean-toolchain"
    toolchain_tag: Optional[str] = None
    if not toolchain_path.is_file():
        findings.append(
            Finding(
                rule_id="LLL001",
                severity="error",
                file="lean-toolchain",
                message="Missing `lean-toolchain` file.",
            )
        )
    else:
        raw_tc = toolchain_path.read_text(encoding="utf-8", errors="replace")
        non_empty_lines = [ln.strip() for ln in raw_tc.splitlines() if ln.strip()]
        if len(non_empty_lines) != 1 or not _TOOLCHAIN_RE.match(non_empty_lines[0]):
            findings.append(
                Finding(
                    rule_id="LLL002",
                    severity="error",
                    file="lean-toolchain",
                    line=1,
                    message="Invalid `lean-toolchain` format; expected single line `org/repo:tag`.",
                )
            )
        else:
            tc_line = non_empty_lines[0]
            toolchain_tag = tc_line.split(":", 1)[1]
            lower_tag = toolchain_tag.lower()
            if "nightly" in lower_tag or "-rc" in lower_tag:
                findings.append(
                    Finding(
                        rule_id="LLL003",
                        severity="warning",
                        file="lean-toolchain",
                        line=1,
                        message=f"Toolchain `{tc_line}` uses a nightly or release-candidate tag.",
                    )
                )

    if profile == "palomar":
        parsed_ver = parse_lean_version(toolchain_tag) if toolchain_tag else None
        if parsed_ver is None or parsed_ver < _PALOMAR_MIN_VERSION:
            shown = toolchain_tag or "<missing>"
            findings.append(
                Finding(
                    rule_id="LLL018",
                    severity="error",
                    file="lean-toolchain",
                    line=1 if toolchain_tag else None,
                    message=f"Palomar profile requires lean-toolchain >= v4.35.0-rc2 (found `{shown}`).",
                )
            )

    # ------------------------------------------------------------------
    # LLL004-LLL005: lakefile.toml / lakefile.lean presence
    # ------------------------------------------------------------------
    toml_path = root / "lakefile.toml"
    lean_path = root / "lakefile.lean"
    has_toml = toml_path.is_file()
    has_lean = lean_path.is_file()

    if not has_toml and not has_lean:
        findings.append(
            Finding(
                rule_id="LLL004",
                severity="error",
                file=".",
                message="Neither `lakefile.toml` nor `lakefile.lean` was found.",
            )
        )
    elif has_toml and has_lean:
        findings.append(
            Finding(
                rule_id="LLL005",
                severity="error",
                file="lakefile.toml",
                message="Both `lakefile.toml` and `lakefile.lean` exist; remove one to avoid ambiguity.",
            )
        )

    # Track declared libs and required packages across lakefile
    declared_lib_names: Set[str] = set()
    declared_require_names: List[str] = []

    # ------------------------------------------------------------------
    # LLL006-LLL012: lakefile.toml checks
    # ------------------------------------------------------------------
    if has_toml:
        raw_toml = toml_path.read_text(encoding="utf-8", errors="replace")
        toml_data: Optional[Dict[str, Any]] = None
        try:
            toml_data = loads_toml(raw_toml)
        except TOMLDecodeError as exc:
            findings.append(
                Finding(
                    rule_id="LLL006",
                    severity="error",
                    file="lakefile.toml",
                    message=f"Invalid TOML in `lakefile.toml`: {exc}",
                )
            )

        if toml_data is not None:
            pkg_name = toml_data.get("name")
            if not isinstance(pkg_name, str) or not pkg_name.strip():
                findings.append(
                    Finding(
                        rule_id="LLL006",
                        severity="error",
                        file="lakefile.toml",
                        message="Missing or empty top-level `name` in `lakefile.toml`.",
                    )
                )

            top_src_dir = toml_data.get("srcDir", "")
            if not isinstance(top_src_dir, str):
                top_src_dir = ""

            lean_libs = toml_data.get("lean_lib", [])
            lean_exes = toml_data.get("lean_exe", [])
            requires = toml_data.get("require", [])

            if not isinstance(lean_libs, list):
                lean_libs = []
            if not isinstance(lean_exes, list):
                lean_exes = []
            if not isinstance(requires, list):
                requires = []

            seen_libs: Set[str] = set()
            seen_exes: Set[str] = set()
            seen_reqs: Set[str] = set()
            all_targets: Set[str] = set()

            for entry in lean_libs:
                if not isinstance(entry, dict):
                    continue
                name = entry.get("name")
                if not isinstance(name, str) or not name.strip():
                    continue
                if name in seen_libs:
                    findings.append(
                        Finding(
                            rule_id="LLL007",
                            severity="error",
                            file="lakefile.toml",
                            message=f"Duplicate `[[lean_lib]]` entry `{name}`.",
                        )
                    )
                seen_libs.add(name)
                declared_lib_names.add(name)
                all_targets.add(name)

                src_dir = entry.get("srcDir", top_src_dir)
                if not isinstance(src_dir, str):
                    src_dir = top_src_dir
                roots = entry.get("roots")
                if isinstance(roots, list) and roots:
                    root_names = [r for r in roots if isinstance(r, str) and r.strip()]
                else:
                    root_names = [name]
                for mod_root in root_names:
                    if not _target_source_exists(root, src_dir, mod_root):
                        findings.append(
                            Finding(
                                rule_id="LLL012",
                                severity="warning",
                                file="lakefile.toml",
                                message=f"Missing source file or directory for `lean_lib` root `{mod_root}`.",
                            )
                        )

            for entry in lean_exes:
                if not isinstance(entry, dict):
                    continue
                name = entry.get("name")
                if not isinstance(name, str) or not name.strip():
                    continue
                if name in seen_exes:
                    findings.append(
                        Finding(
                            rule_id="LLL007",
                            severity="error",
                            file="lakefile.toml",
                            message=f"Duplicate `[[lean_exe]]` entry `{name}`.",
                        )
                    )
                seen_exes.add(name)
                all_targets.add(name)

                src_dir = entry.get("srcDir", top_src_dir)
                if not isinstance(src_dir, str):
                    src_dir = top_src_dir
                exe_root = entry.get("root", name)
                if isinstance(exe_root, str) and exe_root.strip():
                    if not _target_source_exists(root, src_dir, exe_root):
                        findings.append(
                            Finding(
                                rule_id="LLL012",
                                severity="warning",
                                file="lakefile.toml",
                                message=f"Missing source file or directory for `lean_exe` root `{exe_root}`.",
                            )
                        )

            default_targets = toml_data.get("defaultTargets", [])
            if isinstance(default_targets, list):
                for tgt in default_targets:
                    if isinstance(tgt, str) and tgt not in all_targets:
                        findings.append(
                            Finding(
                                rule_id="LLL008",
                                severity="error",
                                file="lakefile.toml",
                                message=f"`defaultTargets` references undefined target `{tgt}`.",
                            )
                        )

            for entry in requires:
                if not isinstance(entry, dict):
                    continue
                req_name = entry.get("name")
                if isinstance(req_name, str) and req_name.strip():
                    if req_name in seen_reqs:
                        findings.append(
                            Finding(
                                rule_id="LLL007",
                                severity="error",
                                file="lakefile.toml",
                                message=f"Duplicate `[[require]]` entry `{req_name}`.",
                            )
                        )
                    seen_reqs.add(req_name)
                    declared_require_names.append(req_name)

                git_url = entry.get("git")
                local_path = entry.get("path")
                rev = entry.get("rev")

                if isinstance(git_url, str) and git_url.strip():
                    if git_url.strip().lower().startswith("http://"):
                        findings.append(
                            Finding(
                                rule_id="LLL011",
                                severity="error",
                                file="lakefile.toml",
                                message=f"Insecure `http://` git URL for `{req_name or git_url}`: `{git_url}`.",
                            )
                        )
                    if not isinstance(rev, str) or not rev.strip():
                        findings.append(
                            Finding(
                                rule_id="LLL009",
                                severity=strict_pin_sev,
                                file="lakefile.toml",
                                message=f"Git dependency `{req_name or git_url}` is missing `rev`.",
                            )
                        )
                    elif rev.strip().lower() in _MUTABLE_REVS:
                        findings.append(
                            Finding(
                                rule_id="LLL010",
                                severity=strict_pin_sev,
                                file="lakefile.toml",
                                message=f"Git dependency `{req_name or git_url}` pins mutable branch `{rev}`.",
                            )
                        )
                elif local_path is None:
                    # Reservoir or other remote require without rev
                    if isinstance(rev, str) and rev.strip().lower() in _MUTABLE_REVS:
                        findings.append(
                            Finding(
                                rule_id="LLL010",
                                severity=strict_pin_sev,
                                file="lakefile.toml",
                                message=f"Dependency `{req_name}` pins mutable branch `{rev}`.",
                            )
                        )

    # ------------------------------------------------------------------
    # lakefile.lean lightweight regex checks
    # ------------------------------------------------------------------
    if has_lean:
        raw_lean = lean_path.read_text(encoding="utf-8", errors="replace")
        cleaned_lean = _strip_lean_comments(raw_lean)

        for match in _LEAN_REQUIRE_GIT_RE.finditer(cleaned_lean):
            req_name = match.group(1)
            git_url = match.group(2)
            rev = match.group(3)
            line_no = _line_of_offset(cleaned_lean, match.start())
            if git_url.strip().lower().startswith("http://"):
                findings.append(
                    Finding(
                        rule_id="LLL011",
                        severity="error",
                        file="lakefile.lean",
                        line=line_no,
                        message=f"Insecure `http://` git URL for `{req_name}`: `{git_url}`.",
                    )
                )
            if rev is None or not rev.strip():
                findings.append(
                    Finding(
                        rule_id="LLL009",
                        severity=strict_pin_sev,
                        file="lakefile.lean",
                        line=line_no,
                        message=f"Git dependency `{req_name}` in `lakefile.lean` is missing `@ \"rev\"`.",
                    )
                )
            elif rev.strip().lower() in _MUTABLE_REVS:
                findings.append(
                    Finding(
                        rule_id="LLL010",
                        severity=strict_pin_sev,
                        file="lakefile.lean",
                        line=line_no,
                        message=f"Git dependency `{req_name}` in `lakefile.lean` pins mutable branch `{rev}`.",
                    )
                )

        lean_targets = list(_LEAN_TARGET_RE.finditer(cleaned_lean))
        if not lean_targets:
            findings.append(
                Finding(
                    rule_id="LLL022",
                    severity="warning",
                    file="lakefile.lean",
                    message="`lakefile.lean` declares no `lean_lib` or `lean_exe` targets.",
                )
            )
        for m in _LEAN_LIB_ONLY_RE.finditer(cleaned_lean):
            lib_name = m.group(1) or m.group(2) or m.group(3)
            if lib_name:
                declared_lib_names.add(lib_name)

    # ------------------------------------------------------------------
    # LLL013-LLL016, LLL021: lake-manifest.json checks
    # ------------------------------------------------------------------
    manifest_path = root / "lake-manifest.json"
    if manifest_path.is_file():
        raw_manifest = manifest_path.read_text(encoding="utf-8", errors="replace")
        manifest_data: Optional[Dict[str, Any]] = None
        try:
            parsed = json.loads(raw_manifest)
            if not isinstance(parsed, dict):
                findings.append(
                    Finding(
                        rule_id="LLL013",
                        severity="error",
                        file="lake-manifest.json",
                        message="`lake-manifest.json` top-level value must be a JSON object.",
                    )
                )
            else:
                manifest_data = parsed
        except json.JSONDecodeError as exc:
            findings.append(
                Finding(
                    rule_id="LLL013",
                    severity="error",
                    file="lake-manifest.json",
                    message=f"Invalid JSON in `lake-manifest.json`: {exc.msg}",
                )
            )

        if manifest_data is not None:
            for required_dir_key in ("packagesDir", "lakeDir"):
                val = manifest_data.get(required_dir_key)
                if not isinstance(val, str) or not val.strip():
                    findings.append(
                        Finding(
                            rule_id="LLL014",
                            severity="warning",
                            file="lake-manifest.json",
                            message=f"`lake-manifest.json` is missing `{required_dir_key}`.",
                        )
                    )

            packages = manifest_data.get("packages", [])
            manifest_pkg_names: Set[str] = set()
            if isinstance(packages, list):
                for pkg in packages:
                    if not isinstance(pkg, dict):
                        continue
                    pname = pkg.get("name")
                    if isinstance(pname, str) and pname.strip():
                        if pname in manifest_pkg_names:
                            findings.append(
                                Finding(
                                    rule_id="LLL015",
                                    severity="error",
                                    file="lake-manifest.json",
                                    message=f"Duplicate package `{pname}` in `lake-manifest.json`.",
                                )
                            )
                        manifest_pkg_names.add(pname)

                    pkg_type = pkg.get("type")
                    rev = pkg.get("rev")
                    if pkg_type == "git" or rev is not None:
                        if not isinstance(rev, str) or not _HEX_SHA_RE.match(rev.strip()):
                            findings.append(
                                Finding(
                                    rule_id="LLL016",
                                    severity="warning",
                                    file="lake-manifest.json",
                                    message=(
                                        f"Package `{pname or '<unknown>'}` in `lake-manifest.json` "
                                        f"has non-SHA `rev` `{rev}`."
                                    ),
                                )
                            )

            for req_name in declared_require_names:
                if req_name not in manifest_pkg_names:
                    findings.append(
                        Finding(
                            rule_id="LLL021",
                            severity="warning",
                            file="lake-manifest.json",
                            message=f"Required package `{req_name}` from `lakefile.toml` is missing in `lake-manifest.json`.",
                        )
                    )

    # ------------------------------------------------------------------
    # LLL017, LLL019, LLL020: profile-specific checks
    # ------------------------------------------------------------------
    if profile == "palomar":
        missing_libs = [lib for lib in ("Challenge", "Solution") if lib not in declared_lib_names]
        if missing_libs:
            findings.append(
                Finding(
                    rule_id="LLL017",
                    severity="error",
                    file="lakefile.toml" if has_toml else ("lakefile.lean" if has_lean else "."),
                    message=f"Palomar profile requires lean_lib target(s): {', '.join(missing_libs)}.",
                )
            )

        comparator_path = root / "comparator.json"
        if not comparator_path.is_file():
            findings.append(
                Finding(
                    rule_id="LLL019",
                    severity="error",
                    file="comparator.json",
                    message="Palomar profile requires `comparator.json` in the project root.",
                )
            )
        else:
            try:
                json.loads(comparator_path.read_text(encoding="utf-8", errors="replace"))
            except json.JSONDecodeError as exc:
                findings.append(
                    Finding(
                        rule_id="LLL019",
                        severity="error",
                        file="comparator.json",
                        message=f"Invalid JSON in `comparator.json`: {exc.msg}",
                    )
                )

    if profile in ("strict", "palomar"):
        gi_finding = _check_gitignore_lake(root)
        if gi_finding is not None:
            findings.append(gi_finding)

    # Filter ignored rules
    ignored_ids = normalize_ignores(ignore)
    if ignored_ids:
        findings = [f for f in findings if f.rule_id not in ignored_ids]

    # Sort deterministically by file, line, rule_id
    findings.sort(key=lambda f: (f.file, f.line or 0, f.rule_id, f.message))

    error_count = sum(1 for f in findings if f.severity == "error")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    info_count = sum(1 for f in findings if f.severity == "info")
    status = "fail" if should_fail(findings, fail_on) else "pass"

    return LintResult(
        project_dir=str(project_dir),
        profile=profile,
        findings=findings,
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        status=status,
    )
