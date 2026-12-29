# Add a changelog

Status: ready
Source: https://github.com/JaStBu/infra-doc/issues/10

## Goal and scope

- Add `CHANGELOG.md` at the repo root in [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) style.
- It has one `## [Unreleased]` section that lists the new `infra_doc` package skeleton (from commit `e118557`, PR #6).
- Out of scope:
  - Release automation that updates the changelog. `.github/workflows/release.yml` keeps using `--generate-notes`, and `.github/**` must not change.
  - Entries for CI, agent, tooling or dependency commits.
  - Version sections. No tag or release exists yet, and `pyproject.toml` has version `0.0.0`.
  - Changes to the README or other docs.

## Acceptance criteria

1. `CHANGELOG.md` exists at the repo root.
2. It starts with `# Changelog`, a sentence that it records all notable changes, and a note that the format follows Keep a Changelog and the project uses Semantic Versioning, with links to both.
3. It has exactly one version section, `## [Unreleased]`, with an `### Added` subsection.
4. Under `### Added`, one entry describes the `infra_doc` package skeleton: the importable package `infra_doc` under `src/`, `infra_doc.__version__` read from the installed package metadata (`"unknown"` if the package is not installed), and a smoke test.
5. A reference link at the bottom defines `[Unreleased]` as `https://github.com/JaStBu/infra-doc/commits/main`. There is no tag yet, so a compare link would be broken.
6. No other file changes, apart from deleting this plan before merge.
7. `uv run pytest` and `sast-hub run` pass.

## Relevant files

- To create: `CHANGELOG.md`.
- Read for content: `src/infra_doc/__init__.py`, `tests/test_smoke.py`, `pyproject.toml`.
- Must not be touched: `.github/**`, `opencode.json`, `opencode.jsonc`, `.opencode/**`, `.agents/agent-hub.json`, `tools.json`, `renovate.json`, `secops.json`, `sast.json`, all source and test files.

## Implementation phases

### Phase 1: create `CHANGELOG.md`

- Write the file with this structure:
  - `# Changelog`
  - The standard intro: "All notable changes to this project will be documented in this file." Then the format note, linking `https://keepachangelog.com/en/1.1.0/` and `https://semver.org/spec/v2.0.0.html`.
  - `## [Unreleased]`
  - `### Added`
  - One bullet, for example: "`infra_doc` package skeleton: importable package under `src/infra_doc`, `__version__` from the installed package metadata (`"unknown"` if not installed), and a smoke test."
  - The reference link `[Unreleased]: https://github.com/JaStBu/infra-doc/commits/main`.
- Keep the content in English and use Markdown like `README.md`.
- Checks: `uv run pytest`; `sast-hub run`.

## Verification

1. `test -f CHANGELOG.md && grep -c '^## \[' CHANGELOG.md` prints `1`.
2. `grep -n '^## \[Unreleased\]' CHANGELOG.md` and `grep -n '^### Added' CHANGELOG.md` each find one line.
3. `grep -n 'infra_doc' CHANGELOG.md` finds the skeleton entry.
4. `git status --porcelain` lists only `CHANGELOG.md` (and this plan, if it is still present).
5. `uv run pytest` passes (1 test).
6. `sast-hub run` reports no findings.
7. *Manual*: the rendered `CHANGELOG.md` on GitHub shows a working `Unreleased` link.

## Assumptions, risks, open points

- Assumption: only the package skeleton counts as a user-visible change. CI, agent and tooling commits are left out, as the issue asks.
- Assumption: Semantic Versioning is stated because `release.yml` bumps major/minor/patch versions (plus rc versions).
- Risk: the release workflow does not move `Unreleased` entries into a version section. Until it does, maintainers must do this by hand at release time. A workflow change can be proposed in the PR description; `.github/**` must not be edited.
- Open points: none.

## Documentation impact

- `CHANGELOG.md` itself is the new documentation. Nothing else needs updating.
