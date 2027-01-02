"""Command line interface: `infra-doc validate`, `infra-doc schema` and `infra-doc diagram`."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .diagram import DiagramConfig, DiagramSpec, render_diagram, render_diagrams
from .loader import InventoryError, _unique_object, load_inventory
from .model import json_schema
from .scope import ScopeRule, Selector


class _RuleAction(argparse.Action):
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        rules = getattr(namespace, self.dest)
        if rules is None:
            rules = []
        kind = (option_string or "").removeprefix("--")
        rules.append((kind, values))
        setattr(namespace, self.dest, rules)


def _print_validation_error(file: Path, error: ValidationError) -> None:
    for item in error.errors():
        location = ".".join(map(str, item["loc"]))
        if location:
            print(f"{file}: {location}: {item['msg']}", file=sys.stderr)
        else:
            print(f"{file}: {item['msg']}", file=sys.stderr)


def _diagram(arguments: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if arguments.config is not None:
        if arguments.type is not None or arguments.rules:
            parser.error("--type, --include and --exclude cannot be used with --config")
        config_file = Path(arguments.config)
        try:
            text = config_file.read_text(encoding="utf-8-sig")
            raw = json.loads(text, object_pairs_hook=_unique_object)
        except OSError as error:
            print(f"{config_file}: unreadable: {error.strerror}", file=sys.stderr)
            return 1
        except (ValueError, TypeError, RecursionError) as error:
            print(f"{config_file}: invalid syntax: {error}", file=sys.stderr)
            return 1
        try:
            config = DiagramConfig.model_validate(raw)
        except ValidationError as error:
            _print_validation_error(config_file, error)
            return 1
        if arguments.path is not None:
            data_path = Path(arguments.path)
        elif config.data is not None:
            data_path = Path(config.data)
            if not data_path.is_absolute():
                data_path = config_file.parent / data_path
        else:
            parser.error("missing data path: pass <path> or set 'data' in the config file")
        try:
            inventory = load_inventory(data_path)
        except InventoryError as error:
            print(error, file=sys.stderr)
            return 1
        if arguments.diagram_id is not None:
            spec = next((item for item in config.diagrams if item.id == arguments.diagram_id), None)
            if spec is None:
                print(f"{config_file}: unknown diagram id '{arguments.diagram_id}'", file=sys.stderr)
                return 1
            print(render_diagram(inventory, spec))
            return 0
        print(json.dumps(render_diagrams(inventory, config.diagrams), indent=2))
        return 0

    if arguments.diagram_id is not None:
        parser.error("--id requires --config")
    if arguments.path is None:
        parser.error("missing path or --config")
    if arguments.type is None:
        parser.error("missing --type")
    rules: list[ScopeRule] = []
    for kind, value in arguments.rules or []:
        key, separator, pattern = value.partition("=")
        if not separator or not key:
            parser.error(f"invalid rule '{value}', expected KEY=REGEX")
        try:
            selector = Selector.model_validate({key: pattern})
        except ValidationError as error:
            parser.error(f"invalid selector '{value}': {error.errors()[0]['msg']}")
        if kind == "include":
            rules.append(ScopeRule(include=selector))
        else:
            rules.append(ScopeRule(exclude=selector))
    spec = DiagramSpec(id="diagram", type=arguments.type, scope=rules)
    try:
        inventory = load_inventory(arguments.path)
    except InventoryError as error:
        print(error, file=sys.stderr)
        return 1
    print(render_diagram(inventory, spec))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="infra-doc", description="Validate infra-doc inventories and generate diagrams."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="validate a file or directory")
    validate.add_argument("path")
    commands.add_parser("schema", help="print the JSON Schema of inventory files")
    diagram = commands.add_parser("diagram", help="print a Mermaid diagram")
    diagram.add_argument("path", nargs="?")
    diagram.add_argument("--type", choices=("logical", "physical"))
    diagram.add_argument("--config", metavar="FILE")
    diagram.add_argument("--id", dest="diagram_id", metavar="ID")
    diagram.add_argument("--include", dest="rules", action=_RuleAction, metavar="KEY=REGEX")
    diagram.add_argument("--exclude", dest="rules", action=_RuleAction, metavar="KEY=REGEX")
    arguments = parser.parse_args(argv)

    if arguments.command == "schema":
        print(json.dumps(json_schema(), indent=2))
        return 0
    if arguments.command == "diagram":
        return _diagram(arguments, parser)
    try:
        load_inventory(arguments.path)
    except InventoryError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"{arguments.path}: valid")
    return 0
