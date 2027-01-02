"""Selectors and ordered scope rules for filtered views of an inventory."""

import re
from collections.abc import Sequence
from typing import Any, Literal, Self

from pydantic import ConfigDict, model_validator

from .model import Inventory, Link, Network, Node, PowerLink, _Model

Target = Literal["nodes", "networks", "links", "power"]
_TYPE_KEYS = ("nodes", "networks", "links", "power")
_FIELDS = (*_TYPE_KEYS, "id", "kind", "name", "tags")


class Selector(_Model):
    """Regex-based filter for one element type; all given fields must match."""

    model_config = ConfigDict(frozen=True)

    nodes: str | None = None
    networks: str | None = None
    links: str | None = None
    power: str | None = None
    id: str | None = None
    kind: str | None = None
    name: str | None = None
    tags: str | None = None

    @model_validator(mode="after")
    def _check_and_compile(self) -> Self:
        present = [key for key in _TYPE_KEYS if getattr(self, key) is not None]
        if len(present) > 1:
            raise ValueError("a selector targets only one of nodes, networks, links or power")
        if not any(getattr(self, field) is not None for field in _FIELDS):
            raise ValueError("a selector needs at least one key")
        target = self.target
        if self.kind is not None and target != "nodes":
            raise ValueError("'kind' is only allowed for nodes")
        if target in ("links", "power"):
            for field in ("name", "tags"):
                if getattr(self, field) is not None:
                    raise ValueError(f"'{field}' is not allowed for {target}")
        for field in _FIELDS:
            value = getattr(self, field)
            if value is not None:
                try:
                    re.compile(value)
                except (re.error, OverflowError) as error:
                    raise ValueError(f"invalid regex '{value}': {error}") from error
        return self

    @property
    def target(self) -> Target:
        if self.networks is not None:
            return "networks"
        if self.links is not None:
            return "links"
        if self.power is not None:
            return "power"
        return "nodes"

    def _pattern(self, field: str) -> re.Pattern[str] | None:
        value = getattr(self, field)
        return None if value is None else re.compile(value)

    def _matches_any(self, field: str, values: Sequence[str]) -> bool:
        pattern = self._pattern(field)
        if pattern is None:
            return True
        return any(pattern.search(value) for value in values)

    def _matches_name_and_tags(self, name: str | None, tags: list[str]) -> bool:
        name_pattern = self._pattern("name")
        if name_pattern is not None and (name is None or not name_pattern.search(name)):
            return False
        return self._matches_any("tags", tags)

    def matches_node(self, node: Node) -> bool:
        if not self._matches_any("nodes", [node.id]) or not self._matches_any("id", [node.id]):
            return False
        return self._matches_any("kind", [node.kind]) and self._matches_name_and_tags(node.name, node.tags)

    def matches_network(self, network: Network) -> bool:
        if not self._matches_any("networks", [network.id]) or not self._matches_any("id", [network.id]):
            return False
        return self._matches_name_and_tags(network.name, network.tags)

    def matches_link(self, link: Link) -> bool:
        keys = (str(link.a), str(link.b))
        return self._matches_any("links", keys) and self._matches_any("id", keys)

    def matches_power(self, power: PowerLink) -> bool:
        keys = (str(power.source), str(power.target))
        return self._matches_any("power", keys) and self._matches_any("id", keys)


class ScopeRule(_Model):
    """Include or exclude the elements matching a selector."""

    model_config = ConfigDict(frozen=True)

    include: Selector | None = None
    exclude: Selector | None = None

    @model_validator(mode="after")
    def _check_one(self) -> Self:
        if (self.include is None) == (self.exclude is None):
            raise ValueError("a scope rule needs exactly one of 'include' or 'exclude'")
        return self


def _selector(rule: ScopeRule) -> Selector:
    if rule.include is not None:
        return rule.include
    if rule.exclude is not None:
        return rule.exclude
    raise ValueError("a scope rule needs exactly one of 'include' or 'exclude'")


def _matches(selector: Selector, target: Target, item: Any) -> bool:
    if target == "nodes":
        return selector.matches_node(item)
    if target == "networks":
        return selector.matches_network(item)
    if target == "links":
        return selector.matches_link(item)
    return selector.matches_power(item)


def _select_indices(items: Sequence[Any], rules: Sequence[ScopeRule], target: Target) -> list[int]:
    target_rules = [rule for rule in rules if _selector(rule).target == target]
    if not target_rules:
        return list(range(len(items)))
    selected = set() if target_rules[0].include is not None else set(range(len(items)))
    for rule in target_rules:
        selector = _selector(rule)
        is_include = rule.include is not None
        for index, item in enumerate(items):
            if _matches(selector, target, item):
                if is_include:
                    selected.add(index)
                else:
                    selected.discard(index)
    return sorted(selected)


def apply_scope(inventory: Inventory, rules: Sequence[ScopeRule]) -> Inventory:
    """Return a filtered copy of the inventory; references are not revalidated."""
    node_indices = _select_indices(inventory.nodes, rules, "nodes")
    selected_nodes = {inventory.nodes[index].id for index in node_indices}
    network_indices = _select_indices(inventory.networks, rules, "networks")
    link_indices = [
        index
        for index in _select_indices(inventory.links, rules, "links")
        if inventory.links[index].a.node in selected_nodes and inventory.links[index].b.node in selected_nodes
    ]
    power_indices = [
        index
        for index in _select_indices(inventory.power, rules, "power")
        if inventory.power[index].source.node in selected_nodes and inventory.power[index].target.node in selected_nodes
    ]
    return inventory.model_copy(
        update={
            "nodes": [inventory.nodes[index] for index in node_indices],
            "networks": [inventory.networks[index] for index in network_indices],
            "links": [inventory.links[index] for index in link_indices],
            "power": [inventory.power[index] for index in power_indices],
        }
    )
