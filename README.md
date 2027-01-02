# infra-doc

Python library for documenting networks and generating architecture diagrams, built with homelabs in mind.

Nodes, interfaces, VLANs and subnets, cables, power connections and Kubernetes clusters are described in YAML or JSON files. infra-doc loads them into one typed inventory and validates all cross-references. It generates logical and physical Mermaid flowchart diagrams: logical diagrams group nodes by network, physical diagrams show cables between ports and power connections.

## Install

Requires Python 3.12 or later. Install from a release tag:

```bash
uv add "infra-doc @ git+https://github.com/JaStBu/infra-doc@<tag>"
```

## Minimal example

`inventory/home.yaml`:

```yaml
nodes:
  - {id: sw1, kind: switch, interfaces: [{name: 1}]}
  - {id: nas, kind: host, interfaces: [{name: eth0}]}
links:
  - {a: "sw1:1", b: "nas:eth0"}
```

```bash
uv run infra-doc validate inventory
uv run infra-doc diagram inventory --type physical
```

```python
from infra_doc import load_inventory

inventory = load_inventory("inventory")
```

## Documentation

- [Usage](docs/usage.md): data layout, API, CLI, editor support and CI validation.
- [Data model](docs/data-model.md): entities, fields and validation rules.
- [Architecture](docs/architecture.md): modules, data flow and extension points.
- [Pipeline](docs/pipeline.md): workflows and releases.
- [Decision records](docs/adr/): why the design is as it is.
- Examples: [simple](examples/simple/README.md) and [extended](examples/extended/README.md).
