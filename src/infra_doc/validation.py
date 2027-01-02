"""Cross-reference validation of an inventory."""

from collections import Counter, defaultdict
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter

from .model import Endpoint, Host, Interface, Inventory, Link, Node, Vm

Location = tuple[str | int, ...]

_POWER_CONSUMERS = ("router", "switch", "host", "ups", "poe_injector", "device")
_MAINS_SOURCES = ("grid", "ups")
_POE_SOURCES = ("switch", "router", "poe_injector")


@dataclass(frozen=True)
class Issue:
    """One validation problem; `source` is the file or label the faulty element came from."""

    location: Location
    message: str
    source: str | None = None

    def __str__(self) -> str:
        parts = [self.source, ".".join(map(str, self.location)), self.message]
        return ": ".join(part for part in parts if part)


class _Index:
    """Lookups by ID; references resolve to the first occurrence."""

    def __init__(self, inventory: Inventory) -> None:
        self.networks = {network.id: network for network in reversed(inventory.networks)}
        self.nodes = {node.id: node for node in reversed(inventory.nodes)}
        self.interfaces = {
            node.id: {interface.name: interface for interface in node.interfaces} for node in self.nodes.values()
        }

    def interface(self, endpoint: Endpoint) -> Interface | None:
        return self.interfaces.get(endpoint.node, {}).get(endpoint.port or "")


def validate_inventory(inventory: Inventory) -> list[Issue]:
    index = _Index(inventory)
    checks = (
        _check_unique_keys(inventory),
        _check_references(inventory, index),
        _check_interface_stacks(inventory),
        _check_links(inventory, index),
        _check_power(inventory, index),
        _check_addressing(inventory, index),
        _check_clusters(inventory, index),
    )
    return [issue for check in checks for issue in check]


def _interfaces(inventory: Inventory) -> Iterator[tuple[Location, Node, Interface]]:
    for n, node in enumerate(inventory.nodes):
        for i, interface in enumerate(node.interfaces):
            yield ("nodes", n, "interfaces", i), node, interface


def _link_key(link: Link) -> frozenset[Endpoint]:
    return frozenset((link.a, link.b))


def _duplicates(items: Iterable[tuple[Location, Hashable]], message: str) -> Iterator[Issue]:
    """One issue for every occurrence of a value used more than once, so that all sources are named."""
    items = list(items)
    counts = Counter(value for _, value in items)
    for location, value in items:
        if counts[value] > 1:
            yield Issue(location, message.format(value))


def _cycle(graph: dict[str, set[str]]) -> list[str] | None:
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        return list(error.args[1])
    return None


def _check_unique_keys(inventory: Inventory) -> Iterator[Issue]:
    for name, elements in (
        ("networks", inventory.networks),
        ("nodes", inventory.nodes),
        ("clusters", inventory.clusters),
    ):
        yield from _duplicates(
            (((name, i, "id"), element.id) for i, element in enumerate(elements)), "duplicate id '{}'"
        )
    link_counts = Counter(_link_key(link) for link in inventory.links)
    for i, link in enumerate(inventory.links):
        if link_counts[_link_key(link)] > 1:
            yield Issue(("links", i), f"duplicate link between '{link.a}' and '{link.b}'")
    power_counts = Counter((power.source, power.target) for power in inventory.power)
    for i, power in enumerate(inventory.power):
        if power_counts[(power.source, power.target)] > 1:
            yield Issue(("power", i), f"duplicate power connection from '{power.source}' to '{power.target}'")


def _check_references(inventory: Inventory, index: _Index) -> Iterator[Issue]:
    for location, node, interface in _interfaces(inventory):
        names = {other.name for other in node.interfaces}
        for field, references in (("members", interface.members), ("parent", [interface.parent])):
            for reference in references:
                if reference is not None and reference not in names:
                    yield Issue((*location, field), f"unknown interface '{reference}' on node '{node.id}'")
        for field, networks in (("untagged", [interface.untagged]), ("tagged", interface.tagged)):
            for network in networks:
                if network is not None and network not in index.networks:
                    yield Issue((*location, field), f"unknown network '{network}'")
    for n, node in enumerate(inventory.nodes):
        if isinstance(node, Vm) and not isinstance(index.nodes.get(node.host), Host):
            yield Issue(("nodes", n, "host"), f"'{node.host}' is not a known node of kind 'host'")
    for i, link in enumerate(inventory.links):
        for end, endpoint in (("a", link.a), ("b", link.b)):
            if endpoint.node not in index.nodes:
                yield Issue(("links", i, end), f"unknown node '{endpoint.node}'")
            elif index.interface(endpoint) is None:
                yield Issue(("links", i, end), f"unknown interface '{endpoint}'")
    for i, power in enumerate(inventory.power):
        for end, endpoint in (("source", power.source), ("target", power.target)):
            if endpoint.node not in index.nodes:
                yield Issue(("power", i, end), f"unknown node '{endpoint.node}'")
            elif power.type == "poe" and index.interface(endpoint) is None:
                yield Issue(("power", i, end), f"unknown interface '{endpoint}'")
    for c, cluster in enumerate(inventory.clusters):
        for m, member in enumerate(cluster.members):
            if member.node not in index.nodes:
                yield Issue(("clusters", c, "members", m, "node"), f"unknown node '{member.node}'")


def _check_interface_stacks(inventory: Inventory) -> Iterator[Issue]:
    for n, node in enumerate(inventory.nodes):
        owners: defaultdict[str, list[str]] = defaultdict(list)
        graph: defaultdict[str, set[str]] = defaultdict(set)
        for interface in node.interfaces:
            for member in interface.members:
                owners[member].append(interface.name)
                graph[interface.name].add(member)
            if interface.parent is not None:
                graph[interface.name].add(interface.parent)
        for i, interface in enumerate(node.interfaces):
            location = ("nodes", n, "interfaces", i)
            masters = owners.get(interface.name, [])
            if len(masters) > 1:
                yield Issue(location, f"'{interface.name}' is a member more than once: {', '.join(masters)}")
            types = {other.type for other in node.interfaces if other.name in masters}
            forbidden: tuple[str, ...] = ()
            if "lag" in types:
                forbidden = ("untagged", "tagged", "addresses")
            elif "bridge" in types:
                forbidden = ("addresses",)
            for field in forbidden:
                if getattr(interface, field):
                    yield Issue((*location, field), f"'{field}' is not allowed on a lag or bridge member")
        if cycle := _cycle(graph):
            yield Issue(("nodes", n, "interfaces"), f"interface cycle: {' -> '.join(cycle)}")


def _check_links(inventory: Inventory, index: _Index) -> Iterator[Issue]:
    used: set[Endpoint] = set()
    seen: set[frozenset[Endpoint]] = set()
    for i, link in enumerate(inventory.links):
        # A repeated link is reported as a duplicate only.
        repeated = _link_key(link) in seen
        seen.add(_link_key(link))
        a, b = index.interface(link.a), index.interface(link.b)
        if a is None or b is None:
            continue
        if {a.type, b.type} not in ({"physical"}, {"virtual", "bridge"}):
            yield Issue(("links", i), f"cannot link {a.type} to {b.type}; use physical-physical or virtual-bridge")
        if "virtual" in (a.type, b.type) and link.medium is not None:
            yield Issue(("links", i, "medium"), "'medium' is not allowed on a virtual link")
        if not repeated:
            for end, endpoint, interface in (("a", link.a, a), ("b", link.b, b)):
                if interface.type in ("physical", "virtual"):
                    if endpoint in used:
                        yield Issue(("links", i, end), f"'{endpoint}' already has a link")
                    used.add(endpoint)
        for endpoint, other, other_interface in ((link.a, link.b, b), (link.b, link.a, a)):
            vm = index.nodes[endpoint.node]
            if isinstance(vm, Vm) and (other.node != vm.host or other_interface.type != "bridge"):
                yield Issue(("links", i), f"a link of VM '{vm.id}' must end on a bridge of its host '{vm.host}'")
    for location, node, interface in _interfaces(inventory):
        if node.kind == "vm" and interface.type == "physical":
            yield Issue((*location, "type"), "a VM cannot have physical interfaces")


def _check_power(inventory: Inventory, index: _Index) -> Iterator[Issue]:
    links = {_link_key(link) for link in inventory.links}
    graph: defaultdict[str, set[str]] = defaultdict(set)
    for i, power in enumerate(inventory.power):
        graph[power.target.node].add(power.source.node)
        source, target = index.nodes.get(power.source.node), index.nodes.get(power.target.node)
        allowed = _MAINS_SOURCES if power.type == "mains" else _POE_SOURCES
        if source is not None and source.kind not in allowed:
            yield Issue(("power", i, "source"), f"a node of kind {source.kind} cannot be a {power.type} source")
        if target is not None and target.kind not in _POWER_CONSUMERS:
            yield Issue(("power", i, "target"), f"a node of kind {target.kind} cannot be powered")
        if power.type == "poe" and frozenset((power.source, power.target)) not in links:
            yield Issue(("power", i), f"poe needs a link between '{power.source}' and '{power.target}'")
    if cycle := _cycle(graph):
        first = next(
            i for i, power in enumerate(inventory.power) if {power.source.node, power.target.node} <= set(cycle)
        )
        yield Issue(("power", first), f"power cycle: {' -> '.join(cycle)}")


def _check_addressing(inventory: Inventory, index: _Index) -> Iterator[Issue]:
    yield from _duplicates(
        (
            (("networks", i, "vlan"), network.vlan)
            for i, network in enumerate(inventory.networks)
            if network.vlan is not None
        ),
        "VLAN {} is used by more than one network",
    )
    for i, network in enumerate(inventory.networks):
        if network.gateway is not None and not any(network.gateway in subnet for subnet in network.subnets):
            yield Issue(("networks", i, "gateway"), f"gateway {network.gateway} is in no subnet of the network")
    for location, _, interface in _interfaces(inventory):
        untagged = index.networks.get(interface.untagged or "")
        if untagged is None:
            continue
        if interface.type == "vlan" and untagged.vlan is None:
            yield Issue((*location, "untagged"), f"network '{untagged.id}' of a vlan interface has no 'vlan'")
        for a, address in enumerate(interface.addresses):
            if untagged.subnets and not any(address.ip in subnet for subnet in untagged.subnets):
                yield Issue((*location, "addresses", a), f"{address} is in no subnet of network '{untagged.id}'")
    yield from _duplicates(
        (
            ((*location, "addresses", a), address.ip)
            for location, _, interface in _interfaces(inventory)
            for a, address in enumerate(interface.addresses)
        ),
        "IP address {} is used more than once",
    )


def _check_clusters(inventory: Inventory, index: _Index) -> Iterator[Issue]:
    for c, cluster in enumerate(inventory.clusters):
        yield from _duplicates(
            ((("clusters", c, "members", m, "node"), member.node) for m, member in enumerate(cluster.members)),
            "node '{}' is a member more than once",
        )
        for m, member in enumerate(cluster.members):
            node = index.nodes.get(member.node)
            if node is not None and node.kind not in ("vm", "host"):
                yield Issue(
                    ("clusters", c, "members", m, "node"), f"a node of kind {node.kind} cannot be a cluster member"
                )
