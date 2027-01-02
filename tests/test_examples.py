from pathlib import Path
from typing import get_args

import pytest

from infra_doc.loader import load_inventory
from infra_doc.model import Interface, Inventory, Node

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture(scope="module")
def extended() -> Inventory:
    return load_inventory(EXAMPLES / "extended")


def test_simple_loads() -> None:
    assert load_inventory(EXAMPLES / "simple").nodes


def test_extended_has_every_node_kind(extended: Inventory) -> None:
    classes = get_args(get_args(Node)[0])
    assert {type(node) for node in extended.nodes} == set(classes)


def above(inventory: Inventory, node: str, name: str) -> list[Interface]:
    """All interfaces reachable upwards from the given one."""
    result = []
    for upper in inventory.upper_interfaces(f"{node}:{name}"):
        result += [upper, *above(inventory, node, upper.name)]
    return result


def types_above(inventory: Inventory, node: str, name: str) -> set[str]:
    return {interface.type for interface in above(inventory, node, name)}


@pytest.mark.parametrize(("switch_port", "host_port"), [("1", "eno1"), ("2", "eno2")])
def test_lacp_cables_have_a_lag_on_both_ends(extended: Inventory, switch_port: str, host_port: str) -> None:
    assert "lag" in types_above(extended, "sw1", switch_port)
    assert "lag" in types_above(extended, "pve1", host_port)


@pytest.mark.parametrize(("switch", "switch_port", "host_port"), [("sw1", "3", "eno1"), ("sw2", "1", "eno2")])
def test_active_backup_cables_have_a_lag_on_the_host_only(
    extended: Inventory, switch: str, switch_port: str, host_port: str
) -> None:
    assert "lag" not in types_above(extended, switch, switch_port)
    assert "lag" in types_above(extended, "pve2", host_port)


def test_vm_bridges_are_reached_through_lag_and_vlan(extended: Inventory) -> None:
    path = {interface.name: interface.type for interface in above(extended, "pve2", "eno1")}
    assert (path["bond0"], path["bond0.10"], path["vmbr10"]) == ("lag", "vlan", "bridge")
