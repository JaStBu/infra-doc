# Add CONTRIBUTING.md

Status: ready
Source: https://github.com/JaStBu/infra-doc/issues/13

## Goal and scope

- Add a root `CONTRIBUTING.md` (English) that describes local setup and the check commands, matching the commands CI runs.
- Out of scope: changes to `.github/**`, `pyproject.toml`, `tools.json`, `sast.json`, source code, tests, README, AGENTS.md; code of conduct, release process, issue templates.

## Acceptance criteria

1. `CONTRIBUTING.md` exists at the repo root; no other file is changed (besides this plan, which is deleted before merge).
2. It lists prerequisites: Python `>=3.12` (from `pyproject.toml` `requires-python`) and uv `>=0.14.0` (from `[tool.uv] required-version`).
3. It gives the setup command `uv sync --locked` (as in `.github/workflows/ci.yml`).
4. It gives the check commands exactly as in the AGENTS.md profile: `uv run pytest` and `sast-hub run`, and mentions the optional coverage variant `uv run pytest --cov=infra_doc --cov-report=term-missing` used by CI.
5. It states that `sast-hub` runs ruff, ruff-format, mypy (on `src`) and semgrep over `src` and `tests` (per `sast.json`), that it is a private tool pinned in `tools.json`, and that contributors without access can rely on the `sast` CI check on pull requests.
6. It states that pull requests must pass the CI checks `code-test` and `sast`.
7. No secrets, tokens or install commands containing credentials appear in the file.

## Relevant files

- Create: `CONTRIBUTING.md`.
- Read for facts (do not change): `pyproject.toml`, `.github/workflows/ci.yml`, `sast.json`, `tools.json`, `AGENTS.md`, `README.md`.
- Must not be touched: `.github/**`, `opencode.json`, `opencode.jsonc`, `.opencode/**`, `.agents/agent-hub.json`, `tools.json`, `renovate.json`, `secops.json`, `sast.json`, and all source/test files.

## Implementation phases

### Phase 1: write CONTRIBUTING.md

- Sections (short, bullet style):
  - `# Contributing to infra-doc` with one-line purpose (reuse README wording).
  - `## Prerequisites`: Python ≥ 3.12, uv ≥ 0.14.0.
  - `## Setup`: clone, then `uv sync --locked` (installs dev group: pytest, pytest-cov).
  - `## Checks`: `uv run pytest`; coverage variant; `sast-hub run` with what it covers and the private-access note (AC 5). Do not reproduce the token-based install from CI; say the pinned version is in `tools.json`.
  - `## Pull requests`: run checks locally before opening; CI checks `code-test` and `sast` must pass.
- Checks after phase: `uv run pytest` passes (unchanged code); `git status --short` shows only `CONTRIBUTING.md` (and the plan file).

## Verification

1. `test -f CONTRIBUTING.md` → exit 0.
2. `grep -F 'uv sync --locked' CONTRIBUTING.md && grep -F 'uv run pytest' CONTRIBUTING.md && grep -F 'sast-hub run' CONTRIBUTING.md` → all three match.
3. `uv run pytest` → all tests pass.
4. `sast-hub run` → passes (if sast-hub is installed; otherwise rely on CI `sast` check).
5. `git status --short` → only `CONTRIBUTING.md` added (plus the plan file).
6. *manual*: read the file; versions and commands match `pyproject.toml`, `ci.yml` and `sast.json`; no secrets.

## Assumptions, risks, open points

- Assumption: "setup and check commands" means local dev setup with uv and the two profile checks; no extra tooling (pre-commit etc.) is introduced.
- Assumption: README and AGENTS.md are not linked to CONTRIBUTING.md; GitHub surfaces the root file automatically. Keeps the change minimal.
- Risk: sast-hub is private, so external contributors cannot run it locally; documented explicitly (AC 5).
- Risk: versions in the doc can drift from `pyproject.toml`/CI; mitigated by naming the source files as authority.
- Issue title "Test protected path" suggests a pipeline test; the requested change (`CONTRIBUTING.md`) touches no protected path.

## Documentation impact

- The new `CONTRIBUTING.md` is the documentation change itself. No updates to README, AGENTS.md or other docs.
