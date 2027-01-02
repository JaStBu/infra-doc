# infra-doc

Python library for documenting networks and generating architecture diagrams, built with homelabs in mind.

## Rules

- Never change `.github/**`; propose workflow changes in the PR description.

## Agent profile

- Checks: `uv run pytest`; `sast-hub run`
- Plans: `docs/plans/<slug>.md`
- Content language: English
- Architecture: docs/architecture.md
- ADRs: docs/adr

## Docs

- [README.md](README.md): read for the purpose of the project.
- [docs/architecture.md](docs/architecture.md): read before changing modules or adding kinds, sources or exporters.
- [docs/data-model.md](docs/data-model.md): read before changing entities, fields or validation rules. After model changes, regenerate the schema: `uv run infra-doc schema > schema/inventory.schema.json`.
- [docs/usage.md](docs/usage.md): read before changing the API, CLI or loader behaviour.
- [docs/pipeline.md](docs/pipeline.md): read for CI and releases.
- [docs/adr/](docs/adr/): read before changing a design decision.
