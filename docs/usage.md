# Usage

For repositories that keep their own inventory data. Fields and rules: [Data model](data-model.md).

## Data layout

Use one file, or a directory with any structure. All `*.yaml`, `*.yml` and `*.json` files below it are read in sorted order and their lists are merged.

- Hidden files and directories and empty files are skipped.
- Each file is a mapping with any of `schema_version`, `networks`, `nodes`, `clusters`, `links`, `power` (and `$schema`, which is ignored).
- One node cannot be split across files.
- Duplicate mapping keys are errors.

## API

```python
from infra_doc import InventoryError, load_inventory

try:
    inventory = load_inventory("inventory")
except InventoryError as error:
    for issue in error.issues:
        print(issue.source, issue.location, issue.message)
else:
    print(inventory.upper_interfaces("pve1:eno1"))
```

| Function | Purpose |
|---|---|
| `load_inventory(path)` | load a file or directory |
| `build_inventory(documents)` | merge `(source label, data)` pairs from any source |
| `validate_inventory(inventory)` | check an `Inventory` built in code; returns issues |
| `json_schema()` | JSON Schema of one file |

`load_inventory` and `build_inventory` raise `InventoryError`.

## CLI

| Command | Output | Exit code |
|---|---|---|
| `infra-doc validate <path>` | issues on stderr | 0 valid, 1 invalid |
| `infra-doc schema` | JSON Schema on stdout | 0 |

Usage errors exit with 2.

## Editor support

With the VS Code YAML extension, point each file to the schema in its first line:

```yaml
# yaml-language-server: $schema=<path or URL>
```

Either generate it (`uv run infra-doc schema > inventory.schema.json`) and use a relative path, or use the raw GitHub URL of a release tag: `https://raw.githubusercontent.com/JaStBu/infra-doc/<tag>/schema/inventory.schema.json`. The relative paths in the examples work only in this repository. JSON files use a top-level `$schema` key.

The schema checks each file on its own; cross-references are checked by `infra-doc validate`.

## CI validation

With infra-doc as a dependency of the data repository:

```bash
uv sync --locked
uv run infra-doc validate inventory
```

## YAML quoting pitfalls

The loader follows YAML 1.1, except that dates stay strings. Quote:

- endpoints and MAC addresses: `"sw1:1"`, `"02:00:00:00:00:01"`
- `on`, `off`, `yes`, `no` when meant as text
- port names with leading zeros: `"01"`
- IPv6 addresses inside `[...]`: `["fd00::1/64"]`

## Examples

- [simple](../examples/simple/): one file with ISP, router, switch, a host with a VM, UPS.
- [extended](../examples/extended/): several YAML and JSON files with VLANs, LACP and active-backup bonds, PoE, redundant power and a Kubernetes cluster.
