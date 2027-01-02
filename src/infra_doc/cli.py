"""Command line interface: `infra-doc validate <path>` and `infra-doc schema`."""

import argparse
import json
import sys
from collections.abc import Sequence

from .loader import InventoryError, load_inventory
from .model import json_schema


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="infra-doc", description="Validate infra-doc inventories.")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="validate a file or directory")
    validate.add_argument("path")
    commands.add_parser("schema", help="print the JSON Schema of inventory files")
    arguments = parser.parse_args(argv)

    if arguments.command == "schema":
        print(json.dumps(json_schema(), indent=2))
        return 0
    try:
        load_inventory(arguments.path)
    except InventoryError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"{arguments.path}: valid")
    return 0
