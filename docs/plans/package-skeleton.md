# Package skeleton for infra-doc

Status: ready
Source: https://github.com/JaStBu/infra-doc/issues/5

## Goal and scope

- Remove the `pytasting` template leftovers from `pyproject.toml`.
- Replace the invalid package directory `src/infra-doc/` (hyphen, not importable) with the importable package `src/infra_doc/` that exposes `__version__` from the `infra-doc` distribution metadata.
- Add a smoke test so `uv run pytest` collects and passes tests (today it collects none and exits with code 5).
- Out of scope: any CLI, any library features, changes to `.github/**`, `sast.json`, `tools.json` and other protected files, version bump.

## Acceptance criteria

1. `pyproject.toml` contains no `pytasting` reference (`grep -rn pytasting pyproject.toml src tests` finds nothing).
2. `[tool.hatch.build.targets.wheel] packages = ["src/infra_doc"]`.
3. `[project.scripts]` is removed (no CLI module exists; see assumptions).
4. `[project.urls] Repository` stays `https://github.com/JaStBu/infra-doc` (verified correct, no change).
5. `src/infra-doc/` no longer exists; `src/infra_doc/__init__.py` exists and `import infra_doc` works.
6. `infra_doc.__version__` equals `importlib.metadata.version("infra-doc")` when installed, `"unknown"` without metadata.
7. `infra_doc` defines no `__url__` (`grep -rn __url__ src tests` finds nothing).
8. `tests/test_smoke.py` exists; `uv run pytest` passes with ≥1 test.
9. `uv sync --locked` still succeeds (CI uses it).
10. `sast-hub run` passes (ruff, ruff-format, semgrep on `src` and `tests`).

## Relevant files

- Change: `pyproject.toml`.
- Create: `src/infra_doc/__init__.py`, `tests/test_smoke.py`.
- Delete: `src/infra-doc/__init__.py` (and the directory); `tests/.gitkeep` (directory is no longer empty).
- Check only: `uv.lock` (expected unchanged; scripts and wheel packages are not recorded in it).
- Must not touch: `.github/**`, `sast.json`, `tools.json`, `renovate.json`, `secops.json`, `opencode.json(c)`, `.opencode/**`, `.agents/agent-hub.json`.

## Implementation phases

### Phase 1: pyproject.toml

- Delete the `[project.scripts]` table (`pytasting = "pytasting.cli:main"`).
- Set `[tool.hatch.build.targets.wheel] packages = ["src/infra_doc"]`.
- Leave `[project.urls]` unchanged.
- Check: `grep -n pytasting pyproject.toml` → no output.

### Phase 2: package

- `git mv src/infra-doc src/infra_doc` to keep history, then edit `src/infra_doc/__init__.py`:
  - Replace `version("pytasting")` with `version("infra-doc")`.
  - Keep the `try/except PackageNotFoundError` around `__version__` (fallback `"unknown"`).
  - Remove `__url__`, `_project_urls`, the `metadata(...)` call, the `metadata` import and the `__url__` comment.
  - Optionally add a one-line module docstring; nothing else.
- Run `uv sync` (rebuilds the editable install with the new package path).
- Check: `uv run python -c "import infra_doc; print(infra_doc.__version__)"` → `0.0.0`; `grep -n __url__ src/infra_doc/__init__.py` → no output.

### Phase 3: smoke test

- Create `tests/test_smoke.py` (plain pytest functions, no fixtures exist yet):
  - `test_import_and_version`: `infra_doc.__version__ == importlib.metadata.version("infra-doc")`.
  - No `__url__` test.
- Remove `tests/.gitkeep`.
- Check: `uv run pytest` → 1 passed.

### Phase 4: checks

- `uv sync --locked` succeeds; `git diff --stat uv.lock` empty (if uv rewrites the lock, keep the change and note it in the PR).
- `uv run pytest --cov=infra_doc` reports coverage for `src/infra_doc/__init__.py` (CI flag).
- `sast-hub run` (or `uvx --from git+https://github.com/JaStBu/sast-hub@v1 sast-hub run`) passes; fix ruff/format findings in the new files only.

## Verification

1. `grep -rn pytasting pyproject.toml src tests` → no output; `grep -rn __url__ src tests` → no output.
2. `test ! -e src/infra-doc && test -f src/infra_doc/__init__.py` → exit 0.
3. `uv sync --locked` → exit 0.
4. `uv run pytest` → 1 passed, exit 0.
5. `uv run pytest --cov=infra_doc --cov-report=term-missing` → `infra_doc/__init__.py` listed.
6. `sast-hub run` → all checks pass.
7. `uv build` → wheel contains `infra_doc/__init__.py` and no console script (*manual* inspection: `unzip -l dist/*.whl`).

## Assumptions, risks, open points

- Assumption: remove `[project.scripts]` instead of adding a CLI stub; the issue asks for a minimal skeleton and no CLI is specified. A CLI can be added later with its own entry point.
- Decision change (PR review, JaStBu): remove `__url__` and its test; the package exposes only `__version__`. This replaces the earlier assumption to keep `__url__`. `[project.urls]` in `pyproject.toml` stays as package metadata.
- Project URL checked: already `https://github.com/JaStBu/infra-doc`; no change.
- Risk: sast-hub needs access to the private `JaStBu/sast-hub` repo; if unavailable locally, rely on the CI `sast` job and say so in the report.
- Drift (not fixed here, protected path): the comment in `.github/workflows/ci.yml` mentions mypy, but `sast.json` configures only ruff, ruff-format and semgrep. Propose aligning it in the PR description.
- No open points.

## Documentation impact

- None. README describes the purpose only; no usage docs exist yet.
