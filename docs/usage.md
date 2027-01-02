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
| `render_diagram(inventory, spec)` | Mermaid code for one `DiagramSpec` |
| `render_diagrams(inventory, specs)` | `{id: code}` in spec order |
| `apply_scope(inventory, rules)` | filtered copy of an inventory; not revalidated |

`load_inventory` and `build_inventory` raise `InventoryError`.

## CLI

| Command | Output | Exit code |
|---|---|---|
| `infra-doc validate <path>` | issues on stderr | 0 valid, 1 invalid |
| `infra-doc schema` | JSON Schema on stdout | 0 |
| `infra-doc diagram <path> --type {logical,physical} [--include KEY=REGEX]... [--exclude KEY=REGEX]...` | Mermaid code on stdout | 0 ok, 1 invalid inventory, 2 usage |
| `infra-doc diagram --config FILE [--id ID] [<path>]` | JSON `{id: code}` on stdout, or code only with `--id` | 0 ok, 1 invalid inventory or config or unknown `--id`, 2 usage |

Usage errors exit with 2. Config errors include unreadable files, invalid JSON, duplicate keys and schema errors.

## Diagrams

`DiagramSpec` has an `id`, a `type` (`logical` or `physical`) and an optional `scope` list of `ScopeRule`. Output starts with `flowchart LR` and is deterministic in inventory order.

- **logical:** one `subgraph` per selected network that has nodes. A node with exactly one network is placed inside that subgraph; a node with several networks is placed outside with one edge per network. Nodes without a selected network are omitted. A node's networks are the union of `untagged` and `tagged` over all its interfaces, in inventory order. A network whose nodes all have several networks still renders as a group, using an invisible placeholder node because Mermaid renders empty subgraphs as ordinary nodes.
- **physical:** every selected non-VM node, every selected cable between two `physical` interfaces whose end nodes are selected, and every selected power connection whose end nodes are selected. VMs and virtual links never appear.

Labels are escaped with Mermaid entity codes (`#`, `"`, `<`, `>`, `&`, backtick, `\`, `$`, and the colon in `fa:fa-…`) and line breaks become `<br/>`, so that names render literally.

`diagrams.json` describes several diagrams and loads the data once:

```json
{
  "data": "data",
  "diagrams": [
    {"id": "logical", "type": "logical"},
    {"id": "physical", "type": "physical"},
    {"id": "power", "type": "physical", "scope": [{"exclude": {"links": "."}}]}
  ]
}
```

`data` is resolved relative to the config file; a `<path>` argument overrides it. Duplicate diagram IDs are rejected.

### Scope rules

A `ScopeRule` has exactly one of `include` or `exclude` with a `Selector`. The selector's `nodes`, `networks`, `links` or `power` key sets the element type and holds a regex on the element key (node or network ID; for links and power, either endpoint string). Without one of these keys the type is `nodes`. The attribute keys are regexes combined with AND:

- `id`: same as the type key.
- `kind`: nodes only.
- `name` and `tags`: nodes and networks only; `tags` matches if any tag matches. A missing `name` never matches.

Regexes use unanchored `re.search`, so `.` matches every non-empty value and `^poe` matches values starting with `poe`. Invalid combinations and invalid regexes are validation errors.

Rules are evaluated per element type in order. A type starts full if no rule targets it or its first rule is `exclude`, and empty if its first rule is `include`. On the CLI each `--include`/`--exclude` option is one selector with one key, and their relative order is kept. `Selector` and `ScopeRule` are immutable; assigning a field raises a validation error.

- `[{"include": {"nodes": "."}}, {"exclude": {"kind": "^poe"}}]` yields all nodes except `poe_injector`, and links and power between the remaining nodes.
- `[{"exclude": {"links": "."}}]` is a power-only physical diagram; `[{"exclude": {"power": "."}}]` is a network-only one.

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

- [simple](../examples/simple/README.md): one file in `examples/simple/data/` with ISP, router, switch, a host with a VM and UPS; the README shows the logical and physical diagrams generated from CLI arguments.
- [extended](../examples/extended/README.md): several YAML and JSON files in `examples/extended/data/` with VLANs, LACP and active-backup bonds, PoE, redundant power and a Kubernetes cluster; `examples/extended/diagrams.json` defines logical, physical, power-only and network-only diagrams.

Example READMEs keep generated diagrams in marked blocks:

````markdown
<!-- infra-doc-diagram <args> -->
```mermaid
...
```
<!-- /infra-doc-diagram -->
````

`<args>` are the arguments after `diagram`, e.g. `data --type logical` or `--config diagrams.json --id logical`. Regenerate all marked blocks with:

```bash
uv run python examples/script/update_readme.py examples/simple/README.md examples/extended/README.md
uv run python examples/script/update_readme.py --check examples/simple/README.md examples/extended/README.md
```

With `--check` the script writes nothing, lists stale files and exits 1; exit 0 means all files are current. The check command is intended as a CI step. A start marker before the previous block's end marker is an error naming the file and line of the unclosed block; the file is left unchanged.
