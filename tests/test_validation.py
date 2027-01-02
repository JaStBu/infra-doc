from collections.abc import Callable
from typing import Any

import pytest

from infra_doc.model import Inventory
from infra_doc.validation import Issue, validate_inventory

Data = dict[str, Any]


def base() -> Data:
    return {
        "networks": [
            {"id": "lan", "vlan": 10, "subnets": ["192.168.10.0/24"], "gateway": "192.168.10.1"},
            {"id": "flat", "subnets": ["192.168.20.0/24"]},
        ],
        "nodes": [
            {"id": "grid", "kind": "grid"},
            {"id": "ups", "kind": "ups"},
            {"id": "isp", "kind": "isp"},
            {
                "id": "sw",
                "kind": "switch",
                "interfaces": [{"name": "1", "untagged": "lan"}, {"name": "2"}, {"name": "3"}],
            },
            {"id": "ap", "kind": "device", "interfaces": [{"name": "eth0"}]},
            {
                "id": "pve",
                "kind": "host",
                "interfaces": [
                    {"name": "eno1"},
                    {"name": "bond0", "type": "lag", "members": ["eno1"]},
                    {"name": "vmbr0", "type": "bridge", "members": ["bond0"], "untagged": "lan"},
                ],
            },
            {"id": "pve2", "kind": "host", "interfaces": [{"name": "vmbr0", "type": "bridge"}]},
            {
                "id": "vm",
                "kind": "vm",
                "host": "pve",
                "interfaces": [
                    {"name": "eth0", "type": "virtual", "untagged": "lan", "addresses": ["192.168.10.20/24"]}
                ],
            },
        ],
        "clusters": [{"id": "k8s", "kind": "kubernetes", "members": [{"node": "vm", "role": "worker"}]}],
        "links": [
            {"a": "sw:1", "b": "pve:eno1"},
            {"a": "sw:2", "b": "ap:eth0"},
            {"a": "vm:eth0", "b": "pve:vmbr0"},
        ],
        "power": [
            {"source": "grid", "target": "ups"},
            {"source": "ups:out1", "target": "sw"},
            {"source": "sw:2", "target": "ap:eth0", "type": "poe"},
        ],
    }


def node(data: Data, node_id: str) -> Data:
    return next(item for item in data["nodes"] if item["id"] == node_id)


def port(data: Data, node_id: str, index: int = 0) -> Data:
    return node(data, node_id)["interfaces"][index]


def add_port(data: Data, node_id: str, **interface: Any) -> None:
    node(data, node_id)["interfaces"].append(interface)


def issues(data: Data) -> list[Issue]:
    return validate_inventory(Inventory.model_validate(data))


def test_base_is_valid() -> None:
    assert issues(base()) == []


def test_one_sided_lag_is_valid() -> None:
    data = base()
    assert data["links"][0] == {"a": "sw:1", "b": "pve:eno1"}
    assert port(data, "pve", 1)["type"] == "lag"
    assert issues(data) == []


VIOLATIONS: list[tuple[str, Callable[[Data], object], str]] = [
    ("r1-member", lambda d: port(d, "pve", 1).update(members=["eno9"]), "unknown interface 'eno9'"),
    ("r1-parent", lambda d: add_port(d, "pve", name="v", type="vlan", parent="x", untagged="lan"), "interface 'x'"),
    ("r1-network", lambda d: port(d, "sw", 1).update(tagged=["nope"]), "unknown network 'nope'"),
    ("r1-vm-host", lambda d: node(d, "vm").update(host="sw"), "not a known node of kind 'host'"),
    ("r1-link", lambda d: d["links"].append({"a": "sw:9", "b": "pve2:vmbr0"}), "unknown interface 'sw:9'"),
    ("r1-power", lambda d: d["power"].append({"source": "nope", "target": "sw"}), "unknown node 'nope'"),
    ("r1-cluster", lambda d: d["clusters"][0]["members"][0].update(node="nope"), "unknown node 'nope'"),
    (
        "r2-two-masters",
        lambda d: add_port(d, "pve", name="br1", type="bridge", members=["eno1"]),
        "member more than once",
    ),
    (
        "r2-cycle",
        lambda d: add_port(d, "pve2", name="br1", type="bridge", members=["br1"]),
        "interface cycle",
    ),
    ("r2-lag-member", lambda d: port(d, "pve").update(untagged="lan"), "not allowed on a lag or bridge member"),
    (
        "r2-bridge-member",
        lambda d: port(d, "pve", 1).update(addresses=["192.168.10.30/24"]),
        "not allowed on a lag or bridge member",
    ),
    ("r3-lag-end", lambda d: d["links"].append({"a": "sw:3", "b": "pve:bond0"}), "cannot link physical to lag"),
    ("r4-twice", lambda d: d["links"].append({"a": "sw:1", "b": "sw:3"}), "'sw:1' already has a link"),
    ("r5-physical", lambda d: add_port(d, "vm", name="eth1"), "cannot have physical"),
    ("r5-other-host", lambda d: d["links"][2].update(b="pve2:vmbr0"), "bridge of its host"),
    ("r5-medium", lambda d: d["links"][2].update(medium="copper"), "'medium' is not allowed"),
    ("r6-mains", lambda d: d["power"][1].update(source="sw"), "cannot be a mains source"),
    ("r6-poe-source", lambda d: d["power"][2].update(source="pve:eno1"), "cannot be a poe source"),
    ("r6-poe-link", lambda d: d["power"][2].update(source="sw:3"), "poe needs a link"),
    ("r7-target", lambda d: d["power"].append({"source": "grid", "target": "isp"}), "kind isp cannot be powered"),
    ("r7-cycle", lambda d: d["power"].append({"source": "ups", "target": "ups"}), "power cycle"),
    ("r8-vlan", lambda d: d["networks"][1].update(vlan=10), "VLAN 10 is used"),
    (
        "r8-vlan-missing",
        lambda d: add_port(d, "pve2", name="v", type="vlan", parent="vmbr0", untagged="flat"),
        "has no 'vlan'",
    ),
    ("r8-subnet", lambda d: port(d, "vm").update(addresses=["10.0.0.1/24"]), "in no subnet of network 'lan'"),
    ("r8-gateway", lambda d: d["networks"][0].update(gateway="10.0.0.1"), "gateway 10.0.0.1"),
    (
        "r8-ip",
        lambda d: port(d, "sw", 2).update(addresses=["192.168.10.20/32"]),
        "192.168.10.20 is used more than once",
    ),
    ("r9-twice", lambda d: d["clusters"][0]["members"].append({"node": "vm", "role": "worker"}), "more than once"),
    ("r9-kind", lambda d: d["clusters"][0]["members"][0].update(node="sw"), "cannot be a cluster member"),
    ("r10-node", lambda d: d["nodes"].append({"id": "grid", "kind": "grid"}), "duplicate id 'grid'"),
    ("r10-link", lambda d: d["links"].append({"a": "pve:eno1", "b": "sw:1"}), "duplicate link"),
    ("r10-power", lambda d: d["power"].append({"source": "grid", "target": "ups"}), "duplicate power"),
]


@pytest.mark.parametrize(("change", "message"), [v[1:] for v in VIOLATIONS], ids=[v[0] for v in VIOLATIONS])
def test_violation(change: Callable[[Data], object], message: str) -> None:
    data = base()
    change(data)
    assert any(message in issue.message for issue in issues(data))


def test_every_duplicate_occurrence_is_reported() -> None:
    data = base()
    data["links"].append(dict(data["links"][0]))
    assert [issue.location for issue in issues(data)] == [("links", 0), ("links", 3)]
