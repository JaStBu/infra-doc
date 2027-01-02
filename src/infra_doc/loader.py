"""Load YAML/JSON documents and merge them into one validated inventory."""

import json
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .model import Inventory
from .validation import Issue, Location, validate_inventory

_SUFFIXES = (".yaml", ".yml", ".json")
_LISTS = ("networks", "nodes", "clusters", "links", "power")
_NODE_KINDS = ("router", "switch", "host", "vm", "device", "isp", "grid", "ups", "poe_injector")


class InventoryError(Exception):
    """All issues found in one stage: parsing/schema, then duplicates/references."""

    def __init__(self, issues: list[Issue]) -> None:
        super().__init__("\n".join(map(str, issues)))
        self.issues = issues


class _YamlLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys and keeps dates as strings."""

    yaml_implicit_resolvers = {  # noqa: RUF012 (an instance variable in the type stubs)
        first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
        for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }

    # Checked while composing: merge keys (`<<`) rewrite mappings during construction.
    def compose_mapping_node(self, anchor: Any) -> yaml.MappingNode:
        node = super().compose_mapping_node(anchor)
        keys: set[tuple[str, str]] = set()
        for key, _ in node.value:
            if isinstance(key, yaml.ScalarNode):
                if (key.tag, key.value) in keys:
                    raise yaml.composer.ComposerError(None, None, f"duplicate key '{key.value}'", key.start_mark)
                keys.add((key.tag, key.value))
        return node


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key '{key}'")
        result[key] = value
    return result


def _find_files(root: Path) -> list[Path]:
    def fail(error: OSError) -> None:
        raise InventoryError([Issue((), f"unreadable: {error.strerror}", str(error.filename))])

    files: list[Path] = []
    for directory, subdirectories, names in os.walk(root, onerror=fail):
        subdirectories[:] = [name for name in subdirectories if not name.startswith(".")]
        files += [Path(directory, name) for name in names if not name.startswith(".") and name.endswith(_SUFFIXES)]
    return sorted(files)


def load_inventory(path: str | Path) -> Inventory:
    """Load a file, or all YAML/JSON files below a directory (hidden ones are skipped)."""
    root = Path(path)
    if not root.exists():
        raise InventoryError([Issue((), "path does not exist", str(root))])
    files = _find_files(root) if root.is_dir() else [root]
    if not files:
        raise InventoryError([Issue((), "no YAML or JSON file found", str(root))])

    documents: list[tuple[str, Any]] = []
    issues: list[Issue] = []
    for file in files:
        try:
            text = file.read_text(encoding="utf-8-sig")
            if not text.strip():
                continue
            if file.suffix == ".json":
                data = json.loads(text, object_pairs_hook=_unique_object)
            else:
                data = yaml.load(text, Loader=_YamlLoader)
                if data is None:
                    continue
        except OSError as error:
            issues.append(Issue((), f"unreadable: {error.strerror}", str(file)))
        except (yaml.YAMLError, ValueError, TypeError, RecursionError) as error:
            issues.append(Issue((), f"invalid syntax: {error}", str(file)))
        else:
            documents.append((str(file), data))
    return _build(documents, issues)


def build_inventory(documents: Iterable[tuple[str, Mapping[str, Any]]]) -> Inventory:
    """Merge `(source label, data)` pairs into one validated inventory."""
    return _build(documents, [])


def _schema_location(location: Location) -> Location:
    # Pydantic inserts the union tag after the node index.
    if len(location) > 2 and location[0] == "nodes" and location[2] in _NODE_KINDS:
        return location[:2] + location[3:]
    return location


def _build(documents: Iterable[tuple[str, Any]], issues: list[Issue]) -> Inventory:
    merged: dict[str, list[Any]] = {name: [] for name in _LISTS}
    origins: dict[str, list[tuple[str, int]]] = {name: [] for name in _LISTS}
    for source, data in documents:
        if not isinstance(data, Mapping):
            issues.append(Issue((), "top level must be a mapping", source))
            continue
        try:
            document = Inventory.model_validate({key: value for key, value in data.items() if key != "$schema"})
        except ValidationError as error:
            issues += [Issue(_schema_location(e["loc"]), e["msg"], source) for e in error.errors()]
            continue
        for name in _LISTS:
            elements = getattr(document, name)
            merged[name] += elements
            origins[name] += [(source, i) for i in range(len(elements))]
    if issues:
        raise InventoryError(issues)

    inventory = Inventory.model_validate(merged)
    for issue in validate_inventory(inventory):
        name, index = str(issue.location[0]), int(issue.location[1])
        source, local = origins[name][index]
        issues.append(Issue((name, local, *issue.location[2:]), issue.message, source))
    if issues:
        raise InventoryError(issues)
    return inventory
