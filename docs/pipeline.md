# Pipeline

Workflows in `.github/workflows/`. The files are authoritative.

| Workflow | Runs on | Does |
|---|---|---|
| `ci.yml` | pull requests, pushes to `main`, manual | job `code-test`: pytest with coverage report (no threshold); job `sast`: `sast-hub run` with ruff, ruff-format, mypy and semgrep as configured in `sast.json`; sast-hub version from `tools.json` |
| `secops.yml` | pull requests, pushes to `main`, manual | SBOM, license and vulnerability checks configured in `secops.json`, using `secops-hub`; skipped without its read token |
| `release.yml` | manual, and after `secops` | release in two steps, see below |
| `agent.yml` | `ai:*` labels, manual | agent-hub pipeline for planning, implementing and reviewing issues and pull requests |

## Release

1. Run the **Release** workflow on `main` and choose `bump` (`patch`, `minor`, `major`) and optionally `prerelease`. It opens the pull request `Release vX.Y.Z` with the version bump and starts CI on it.
2. Merge it once `code-test` and `sast` pass. After `secops` succeeds on `main`, the workflow tags the merge commit and creates the GitHub release with wheel, sdist and product SBOM.

Do not change `version` in `pyproject.toml` by hand.
