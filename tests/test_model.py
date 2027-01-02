from typing import Any

import pytest
from pydantic import ValidationError

from infra_doc.model import Endpoint, Interface, Inventory, Switch, Vm


def test_kind_selects_node_class() -> None:
    inventory = Inventory.model_validate(
        {"nodes": [{"id": "sw1", "kind": "switch"}, {"id": "vm1", "kind": "vm", "host": "pve1"}]}
    )
    assert [type(node) for node in inventory.nodes] == [Switch, Vm]


@pytest.mark.parametrize(
    "node",
    [
        {"id": "a", "kind": "switch", "colour": "red"},
        {"id": "a", "kind": "toaster"},
        {"id": "a", "kind": "vm"},
        {"id": "a", "kind": "grid", "power_draw_w": 1},
        {"id": "A", "kind": "grid"},
        {"id": "a", "kind": "switch", "power_draw_w": -1},
        {"id": "a", "kind": "host", "interfaces": [{"name": "x"}, {"name": "x"}]},
    ],
)
def test_invalid_node(node: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Inventory.model_validate({"nodes": [node]})


def test_endpoint_splits_at_first_colon_and_serializes_back() -> None:
    inventory = Inventory.model_validate({"links": [{"a": "sw1:te1:0", "b": "pve1:eno1"}]})
    assert inventory.links[0].a == Endpoint("sw1", "te1:0")
    assert inventory.model_dump(mode="json")["links"][0]["a"] == "sw1:te1:0"


@pytest.mark.parametrize("value", ["sw1:", "SW1:1", ":1", 5])
def test_invalid_endpoint(value: Any) -> None:
    with pytest.raises(ValidationError):
        Inventory.model_validate({"power": [{"source": value, "target": "a"}]})


@pytest.mark.parametrize(
    "data",
    [{"links": [{"a": "sw1", "b": "sw2:1"}]}, {"power": [{"source": "sw1:1", "target": "ap", "type": "poe"}]}],
)
def test_required_ports(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Inventory.model_validate(data)


@pytest.mark.parametrize(
    "interface",
    [
        {"name": "a", "members": ["b"]},
        {"name": "a", "type": "lag"},
        {"name": "a", "parent": "b"},
        {"name": "a", "type": "vlan", "untagged": "lan"},
        {"name": "a", "type": "vlan", "parent": "b"},
        {"name": "a", "type": "vlan", "parent": "b", "untagged": "lan", "tagged": ["lan"]},
        {"name": True},
        {"name": 1.5},
    ],
)
def test_invalid_interface(interface: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Interface.model_validate(interface)


def test_vlan_parent_must_not_be_vlan() -> None:
    interfaces = [
        {"name": "eno1"},
        {"name": "eno1.1", "type": "vlan", "parent": "eno1", "untagged": "lan"},
        {"name": "eno1.1.2", "type": "vlan", "parent": "eno1.1", "untagged": "lan"},
    ]
    with pytest.raises(ValidationError, match="must not be a vlan"):
        Inventory.model_validate({"nodes": [{"id": "a", "kind": "host", "interfaces": interfaces}]})


def test_integer_interface_names_become_strings() -> None:
    interface = Interface.model_validate({"name": 1, "type": "lag", "members": [2, 3]})
    assert (interface.name, interface.members) == ("1", ["2", "3"])


@pytest.mark.parametrize("address", ["192.168.10.20", 3232238100, "fd00::1"])
def test_address_needs_prefix_length(address: Any) -> None:
    with pytest.raises(ValidationError):
        Interface.model_validate({"name": "a", "addresses": [address]})


@pytest.mark.parametrize(
    "network",
    [{"id": "a", "subnets": ["192.168.10.0"]}, {"id": "a", "gateway": 1}, {"id": "a", "vlan": 4095}],
)
def test_invalid_network(network: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Inventory.model_validate({"networks": [network]})


@pytest.mark.parametrize("mac", ["AA:BB:CC:00:11:22", "aa-bb-cc-00-11-22", "AABB.CC00.1122"])
def test_mac_is_normalized(mac: str) -> None:
    assert Interface(name="a", mac=mac).mac == "aa:bb:cc:00:11:22"


def test_upper_interfaces() -> None:
    interfaces = [
        {"name": "eno1"},
        {"name": "bond0", "type": "lag", "members": ["eno1"]},
        {"name": "bond0.10", "type": "vlan", "parent": "bond0", "untagged": "lan"},
        {"name": "bond0.20", "type": "vlan", "parent": "bond0", "untagged": "iot"},
        {"name": "vmbr10", "type": "bridge", "members": ["bond0.10"]},
    ]
    inventory = Inventory.model_validate({"nodes": [{"id": "pve1", "kind": "host", "interfaces": interfaces}]})

    def above(port: str) -> list[str]:
        return [i.name for i in inventory.upper_interfaces(f"pve1:{port}")]

    assert above("eno1") == ["bond0"]
    assert above("bond0") == ["bond0.10", "bond0.20"]
    assert above("bond0.10") == ["vmbr10"]
    assert above("vmbr10") == []
