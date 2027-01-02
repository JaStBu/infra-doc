from typing import Any

import pytest
from pydantic import ValidationError

from infra_doc.loader import build_inventory
from infra_doc.model import Inventory
from infra_doc.scope import ScopeRule, Selector, apply_scope


def make_inventory(data: dict[str, Any]) -> Inventory:
    return build_inventory([("t", data)])


def node_ids(inventory: Inventory) -> list[str]:
    return [node.id for node in inventory.nodes]


def test_no_rules_keeps_everything() -> None:
    inventory = make_inventory(
        {
            "networks": [{"id": "lan"}],
            "nodes": [
                {"id": "sw1", "kind": "switch", "interfaces": [{"name": "1", "untagged": "lan"}]},
                {"id": "ap1", "kind": "device", "interfaces": [{"name": "eth0"}]},
            ],
            "links": [{"a": "sw1:1", "b": "ap1:eth0"}],
        }
    )
    result = apply_scope(inventory, [])
    assert result == inventory


def test_issue_example_excludes_poe_injector_and_its_edges() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "grid", "kind": "grid"},
                {"id": "sw1", "kind": "switch", "interfaces": [{"name": "1"}]},
                {"id": "injector1", "kind": "poe_injector", "interfaces": [{"name": "in"}, {"name": "out"}]},
                {"id": "ap1", "kind": "device", "interfaces": [{"name": "eth0"}]},
            ],
            "links": [
                {"a": "sw1:1", "b": "injector1:in"},
                {"a": "injector1:out", "b": "ap1:eth0"},
            ],
            "power": [
                {"source": "grid:wall", "target": "sw1"},
                {"source": "grid:wall", "target": "injector1"},
                {"source": "injector1:out", "target": "ap1:eth0", "type": "poe"},
            ],
        }
    )
    rules = [
        ScopeRule.model_validate({"include": {"nodes": "."}}),
        ScopeRule.model_validate({"exclude": {"kind": "^poe"}}),
    ]
    result = apply_scope(inventory, rules)
    assert node_ids(result) == ["grid", "sw1", "ap1"]
    assert result.links == []
    assert [str(power.source) for power in result.power] == ["grid:wall"]
    assert str(result.power[0].target) == "sw1"


def test_first_rule_exclude_starts_full() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "sw1", "kind": "switch"},
                {"id": "injector1", "kind": "poe_injector"},
            ],
            "networks": [{"id": "lan"}],
        }
    )
    result = apply_scope(inventory, [ScopeRule.model_validate({"exclude": {"kind": "^poe"}})])
    assert node_ids(result) == ["sw1"]
    assert [network.id for network in result.networks] == ["lan"]


def test_rule_order_matters() -> None:
    inventory = make_inventory({"nodes": [{"id": "a", "kind": "switch"}, {"id": "b", "kind": "switch"}]})
    include_a = {"include": {"nodes": "^a$"}}
    exclude_a = {"exclude": {"nodes": "^a$"}}
    included_then_excluded = apply_scope(
        inventory,
        [ScopeRule.model_validate(include_a), ScopeRule.model_validate(exclude_a)],
    )
    assert node_ids(included_then_excluded) == []
    excluded_then_included = apply_scope(
        inventory,
        [ScopeRule.model_validate(exclude_a), ScopeRule.model_validate(include_a)],
    )
    assert node_ids(excluded_then_included) == ["a", "b"]


def test_unanchored_and_tags_and_missing_name() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "poe1", "kind": "poe_injector"},
                {"id": "sw1", "kind": "switch", "name": "Core Switch", "tags": ["prod", "iot"]},
                {"id": "sw2", "kind": "switch", "tags": ["prod"]},
            ]
        }
    )
    # Unanchored: matches a substring of the kind.
    by_kind = apply_scope(inventory, [ScopeRule.model_validate({"include": {"kind": "poe"}})])
    assert node_ids(by_kind) == ["poe1"]
    by_anchor = apply_scope(inventory, [ScopeRule.model_validate({"include": {"kind": "^poe"}})])
    assert node_ids(by_anchor) == ["poe1"]
    # Tags: any tag matching is enough.
    by_tag = apply_scope(inventory, [ScopeRule.model_validate({"include": {"tags": "^iot$"}})])
    assert node_ids(by_tag) == ["sw1"]
    # A missing name never matches.
    by_name = apply_scope(inventory, [ScopeRule.model_validate({"include": {"name": "."}})])
    assert node_ids(by_name) == ["sw1"]


def test_network_name_and_tags() -> None:
    inventory = make_inventory(
        {
            "networks": [
                {"id": "lan", "name": "Home", "tags": ["prod"]},
                {"id": "iot", "tags": ["iot"]},
            ]
        }
    )
    result = apply_scope(inventory, [ScopeRule.model_validate({"include": {"networks": ".", "tags": "^iot$"}})])
    assert [network.id for network in result.networks] == ["iot"]


def test_link_and_power_endpoint_matching() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "ups1", "kind": "ups"},
                {"id": "sw1", "kind": "switch", "interfaces": [{"name": "1"}]},
                {"id": "sw2", "kind": "switch", "interfaces": [{"name": "1"}]},
            ],
            "links": [{"a": "sw1:1", "b": "sw2:1"}],
            "power": [{"source": "ups1:out1", "target": "sw1"}],
        }
    )
    links = apply_scope(
        inventory,
        [ScopeRule.model_validate({"include": {"links": "^sw2:1$"}})],
    )
    assert len(links.links) == 1
    links_other = apply_scope(
        inventory,
        [ScopeRule.model_validate({"include": {"links": "^nope$"}})],
    )
    assert links_other.links == []
    power = apply_scope(
        inventory,
        [ScopeRule.model_validate({"include": {"power": "^ups1:out1$"}})],
    )
    assert len(power.power) == 1
    power_by_source = apply_scope(
        inventory,
        [ScopeRule.model_validate({"include": {"power": "^ups1:"}})],
    )
    assert len(power_by_source.power) == 1
    power_other = apply_scope(
        inventory,
        [ScopeRule.model_validate({"include": {"power": "^nope$"}})],
    )
    assert power_other.power == []


def test_id_field_targets_same_type_key() -> None:
    inventory = make_inventory({"nodes": [{"id": "sw1", "kind": "switch"}, {"id": "sw2", "kind": "switch"}]})
    result = apply_scope(inventory, [ScopeRule.model_validate({"include": {"id": "^sw2$"}})])
    assert node_ids(result) == ["sw2"]


def test_edges_dropped_with_their_nodes() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "grid", "kind": "grid"},
                {"id": "sw1", "kind": "switch", "interfaces": [{"name": "1"}]},
                {"id": "sw2", "kind": "switch", "interfaces": [{"name": "1"}]},
            ],
            "links": [{"a": "sw1:1", "b": "sw2:1"}],
            "power": [
                {"source": "grid:wall", "target": "sw1"},
                {"source": "grid:wall", "target": "sw2"},
            ],
        }
    )
    result = apply_scope(
        inventory,
        [
            ScopeRule.model_validate({"include": {"nodes": "^grid$"}}),
            ScopeRule.model_validate({"include": {"nodes": "^sw1$"}}),
        ],
    )
    assert node_ids(result) == ["grid", "sw1"]
    assert result.links == []
    assert [str(power.target) for power in result.power] == ["sw1"]


def test_order_is_preserved() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "a", "kind": "switch"},
                {"id": "b", "kind": "switch"},
                {"id": "c", "kind": "switch"},
            ]
        }
    )
    result = apply_scope(inventory, [ScopeRule.model_validate({"include": {"nodes": "^[ac]$"}})])
    assert node_ids(result) == ["a", "c"]


@pytest.mark.parametrize(
    "selector",
    [
        {},
        {"nodes": ".", "networks": "."},
        {"links": ".", "kind": "^poe"},
        {"links": ".", "name": "."},
        {"power": ".", "tags": "."},
        {"nodes": "["},
        {"name": "("},
        {"nodes": "a{4294967296}"},
    ],
)
def test_invalid_selector(selector: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Selector.model_validate(selector)


def test_selectors_and_rules_are_immutable() -> None:
    rule = ScopeRule.model_validate({"include": {"nodes": "."}})
    assert rule.include is not None
    with pytest.raises(ValidationError):
        rule.include.nodes = "^sw1$"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        rule.exclude = Selector.model_validate({"nodes": "."})


def test_updated_selector_copy_uses_current_values() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "router", "kind": "router"},
                {"id": "ups1", "kind": "ups"},
            ]
        }
    )
    selector = Selector.model_validate({"nodes": "."})
    updated = selector.model_copy(update={"nodes": "^ups1$"})
    rule = ScopeRule(include=updated)
    result = apply_scope(inventory, [rule])
    assert node_ids(result) == ["ups1"]


@pytest.mark.parametrize("rule", [{}, {"include": {"nodes": "."}, "exclude": {"nodes": "."}}])
def test_invalid_scope_rule(rule: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ScopeRule.model_validate(rule)
