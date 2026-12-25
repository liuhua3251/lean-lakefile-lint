# lean-lakefile-lint

Zero-dependency Python 3.9+ CLI linter and composite GitHub Action for Lean 4 Lake projects (`lakefile.toml`, `lakefile.lean`, `lean-toolchain`, and `lake-manifest.json`).

## Features

- **Zero runtime dependencies**: Uses stdlib `tomllib` on Python 3.11+ and a built-in, tested stdlib TOML subset fallback on Python 3.9–3.10.
- **Comprehensive rule catalog (`LLL001`–`LLL022`)**:
  - `lean-toolchain` validation (`org/repo:tag` format, missing file, nightly/rc warnings) and Lakefile conflict detection (`LLL001`–`LLL005`).
  - `lakefile.toml` checks for package `name`, duplicate `[[lean_lib]]`/`[[lean_exe]]`/`[[require]]` entries, undefined `defaultTargets`, unpinned git `require`, mutable branch pins (`main`/`master`/`HEAD`), insecure `http://` git URLs, and missing source files/directories (`LLL006`–`LLL012`).
  - `lake-manifest.json` checks for valid JSON, `packagesDir`/`lakeDir`, duplicate packages, non-SHA `rev` pins, and `lakefile.toml` drift (`LLL013`–`LLL016`, `LLL021`).
  - `lakefile.lean` lightweight regex checks for unpinned `require ... from git`, insecure `http://` URLs, and missing targets (`LLL009`–`LLL011`, `LLL022`).
  - `--profile palomar` checks for `Challenge` & `Solution` libraries, `lean-toolchain >= v4.35.0-rc2`, valid `comparator.json`, and `.gitignore` ignoring `.lake` (`LLL017`–`LLL020`).
- **Flexible output formats**: `text`, `json`, `markdown`, and `sarif` (SARIF 2.1.0).
- **Rule discovery & guidance**: `lean-lakefile-lint rules` and `lean-lakefile-lint explain <RULE_ID>`.

## Installation

Requires Python 3.9+:

```bash
pip install .
```

Or run directly from source:

```bash
PYTHONPATH=src python3 -m lean_lakefile_lint --help
```

## CLI Usage

### `lint`

```bash
lean-lakefile-lint lint path/to/lean-project \
  --profile default \
  --ignore LLL003 \
  --fail-on error \
  --format text
```

Options:
- `--profile {default,strict,palomar}` (default: `default`)
- `--ignore LLL00x,...`: Repeatable or comma-separated rule IDs to ignore.
- `--fail-on {error,warning,info,none}` (default: `error`)
- `--format {text,json,markdown,sarif}` (default: `text`)

### `rules`

List all rules in `text`, `json`, or `markdown` format:

```bash
lean-lakefile-lint rules --format markdown
```

### `explain`

Show full documentation and remediation for a rule:

```bash
lean-lakefile-lint explain LLL018
```

## GitHub Action Usage

```yaml
- name: Lint Lake configuration
  id: lake_lint
  uses: liuhua3251/lean-lakefile-lint@v0.1.0
  with:
    path: "."
    profile: "strict"
    ignore: ""
    fail-on: "error"
    format: "markdown"
```

### Action Inputs

| Input | Default | Description |
| --- | --- | --- |
| `path` | `.` | Path to the Lean 4 project directory |
| `profile` | `default` | Lint profile (`default`, `strict`, `palomar`) |
| `ignore` | `""` | Comma-separated rule IDs to ignore |
| `fail-on` | `error` | Minimum severity to fail (`error`, `warning`, `info`, `none`) |
| `format` | `markdown` | Output format (`text`, `json`, `markdown`, `sarif`) |

### Action Outputs

| Output | Description |
| --- | --- |
| `error-count` | Number of error findings |
| `warning-count` | Number of warning findings |
| `status` | Overall status (`pass` or `fail`) |

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

Apache License 2.0. See [LICENSE](LICENSE).
