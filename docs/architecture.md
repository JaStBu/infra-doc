# Architecture

## Modules

All modules are in `src/infra_doc/`.

| Module | Responsibility |
|---|---|
| `model.py` | Pydantic models, rules concerning a single object, `Inventory.upper_interfaces`, `json_schema()` |
| `validation.py` | Cross-reference rules: `validate_inventory` returns a list of `Issue` |
| `loader.py` | Reads files, parses, merges and validates: `load_inventory`, `build_inventory`, `InventoryError` |
| `cli.py` | `infra-doc validate` and `infra-doc schema` |

The public API is exported by `__init__.py`. The package is typed (`py.typed`).

## Dependency direction

`cli` → `loader` → `validation` → `model`. A module imports only modules to its right; `cli` and `loader` may skip levels.

## Data flow

1. `load_inventory` finds the files and parses each one.
2. `build_inventory` validates each document as an `Inventory` and concatenates the lists.
3. `validate_inventory` checks the merged inventory; each issue is mapped back to its file and the index within that file.

Errors are collected per stage: parsing and schema first, then duplicates and references.

The library is storage-agnostic and contains no data paths. Each of the five inventory lists can map to one document collection, each element to one document.

`schema/inventory.schema.json` is generated from the models and committed.

## Extension points

- **Node kind:** add a class to the `Node` union in `model.py`, its name to `_NODE_KINDS` in `loader.py`, and, if relevant, to the power and VM rules in `validation.py`. Regenerate the schema.
- **Data source** (e.g. MongoDB): read the documents, remove storage fields such as `_id` and call `build_inventory` with `(source label, data)` pairs.
- **Views and exporters:** consume `Inventory` in new modules. Logical adjacency is derived from it, see [Data model](data-model.md#deriving-the-logical-view).
- **Downstream data:** use `attributes` and `tags`; unknown fields are rejected.
