"""Output formatters (text, JSON, Markdown, SARIF) for lean-lakefile-lint."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Sequence

from . import __version__
from .checks import Finding, LintResult
from .rules import RULES, Rule

_SARIF_LEVEL = {
    "error": "error",
    "warning": "warning",
    "info": "note",
}


def _finding_to_dict(finding: Finding) -> Dict[str, Any]:
    return {
        "rule_id": finding.rule_id,
        "severity": finding.severity,
        "file": finding.file,
        "line": finding.line,
        "message": finding.message,
    }


def format_lint_text(result: LintResult) -> str:
    """Format lint findings as human-readable text."""
    lines: List[str] = []
    for f in result.findings:
        loc = f"{f.file}:{f.line}" if f.line is not None else f.file
        lines.append(f"{loc}: [{f.severity.upper()}] {f.rule_id}: {f.message}")
    if not lines:
        lines.append("No issues found.")
    lines.append(
        f"Summary ({result.profile}): {result.error_count} error(s), "
        f"{result.warning_count} warning(s), {result.info_count} info — {result.status.upper()}"
    )
    return "\n".join(lines) + "\n"


def format_lint_json(result: LintResult) -> str:
    """Format lint findings as JSON."""
    payload: Dict[str, Any] = {
        "project_dir": result.project_dir,
        "profile": result.profile,
        "status": result.status,
        "counts": {
            "errors": result.error_count,
            "warnings": result.warning_count,
            "info": result.info_count,
            "total": len(result.findings),
        },
        "findings": [_finding_to_dict(f) for f in result.findings],
    }
    return json.dumps(payload, indent=2) + "\n"


def format_lint_markdown(result: LintResult) -> str:
    """Format lint findings as a Markdown report."""
    lines: List[str] = [
        "# Lean Lakefile Lint Report",
        "",
        f"- **Profile**: `{result.profile}`",
        f"- **Status**: `{result.status.upper()}`",
        (
            f"- **Findings**: {result.error_count} error(s), "
            f"{result.warning_count} warning(s), {result.info_count} info"
        ),
        "",
    ]
    if result.findings:
        lines.append("| Location | Severity | Rule | Message |")
        lines.append("| --- | --- | --- | --- |")
        for f in result.findings:
            loc = f"{f.file}:{f.line}" if f.line is not None else f.file
            msg = f.message.replace("|", "\\|")
            lines.append(f"| `{loc}` | `{f.severity}` | `{f.rule_id}` | {msg} |")
    else:
        lines.append("_No issues found._")
    return "\n".join(lines) + "\n"


def format_lint_sarif(result: LintResult) -> str:
    """Format lint findings as SARIF 2.1.0 JSON."""
    triggered_ids = sorted({f.rule_id for f in result.findings})
    sarif_rules: List[Dict[str, Any]] = []
    for rid in triggered_ids:
        rule = RULES.get(rid)
        if rule is not None:
            sarif_rules.append(
                {
                    "id": rule.rule_id,
                    "name": rule.name,
                    "shortDescription": {"text": rule.summary},
                    "fullDescription": {"text": rule.description},
                    "defaultConfiguration": {
                        "level": _SARIF_LEVEL.get(rule.default_severity, "warning")
                    },
                }
            )

    sarif_results: List[Dict[str, Any]] = []
    for f in result.findings:
        phys: Dict[str, Any] = {"artifactLocation": {"uri": f.file}}
        if f.line is not None:
            phys["region"] = {"startLine": f.line}
        sarif_results.append(
            {
                "ruleId": f.rule_id,
                "level": _SARIF_LEVEL.get(f.severity, "warning"),
                "message": {"text": f.message},
                "locations": [{"physicalLocation": phys}],
            }
        )

    sarif: Dict[str, Any] = {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "lean-lakefile-lint",
                        "version": __version__,
                        "rules": sarif_rules,
                    }
                },
                "results": sarif_results,
            }
        ],
    }
    return json.dumps(sarif, indent=2) + "\n"


def format_lint_result(result: LintResult, fmt: str = "text") -> str:
    """Dispatch lint result formatting to text, json, markdown, or sarif."""
    if fmt == "text":
        return format_lint_text(result)
    if fmt == "json":
        return format_lint_json(result)
    if fmt == "markdown":
        return format_lint_markdown(result)
    if fmt == "sarif":
        return format_lint_sarif(result)
    raise ValueError(f"Unsupported format: {fmt}")


def format_rules_list(rules: Sequence[Rule], fmt: str = "text") -> str:
    """Format the rule catalog as text, json, or markdown."""
    if fmt == "json":
        payload = [
            {
                "rule_id": r.rule_id,
                "name": r.name,
                "default_severity": r.default_severity,
                "profiles": list(r.profiles),
                "summary": r.summary,
            }
            for r in rules
        ]
        return json.dumps(payload, indent=2) + "\n"

    if fmt == "markdown":
        lines = [
            "| Rule | Severity | Profiles | Summary |",
            "| --- | --- | --- | --- |",
        ]
        for r in rules:
            profs = ", ".join(r.profiles)
            lines.append(f"| `{r.rule_id}` | `{r.default_severity}` | {profs} | {r.summary} |")
        return "\n".join(lines) + "\n"

    if fmt == "text":
        lines = []
        for r in rules:
            profs = ",".join(r.profiles)
            lines.append(f"{r.rule_id}  [{r.default_severity:<7}]  ({profs})  {r.summary}")
        return "\n".join(lines) + "\n"

    raise ValueError(f"Unsupported format: {fmt}")


def format_rule_explanation(rule: Rule) -> str:
    """Format detailed documentation for a single rule."""
    return (
        f"{rule.rule_id} ({rule.name})\n"
        f"Severity : {rule.default_severity}\n"
        f"Profiles : {', '.join(rule.profiles)}\n"
        f"Summary  : {rule.summary}\n\n"
        f"Details:\n  {rule.description}\n\n"
        f"Remediation:\n  {rule.remediation}\n"
    )
