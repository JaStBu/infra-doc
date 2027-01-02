"""Render Mermaid diagrams from a validated inventory."""

import re
from collections.abc import Callable, Sequence
from typing import Literal, Self

from pydantic import Field, model_validator

from .model import Id, Interface, Inventory, Network, Node, Vm, _Model
from .scope import ScopeRule, apply_scope


class DiagramSpec(_Model):
    """One diagram request: type and optional scope rules."""

    id: Id
    type: Literal["logical", "physical"]
    scope: list[ScopeRule] = Field(default_factory=list)


class DiagramConfig(_Model):
    """A `diagrams.json` file: optional data path and one or more diagram specs."""

    data: str | None = None
    diagrams: list[DiagramSpec] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique_ids(self) -> Self:
        seen: set[str] = set()
        for spec in self.diagrams:
            if spec.id in seen:
                raise ValueError(f"duplicate diagram id '{spec.id}'")
            seen.add(spec.id)
        return self


def _mermaid_id(prefix: str, value: str) -> str:
    encoded = value.replace("_", "__").replace("-", "_h")
    return f"{prefix}_{encoded}"


def _escape(value: str) -> str:
    # "#" goes first because every entity code contains it; line breaks go after "<" and ">".
    # Backticks, backslashes, "$" and "fa:fa-" would trigger Markdown, "\n", KaTeX or icon syntax.
    escaped = (
        value.replace("#", "#35;")
        .replace('"', "#quot;")
        .replace("<", "#lt;")
        .replace(">", "#gt;")
        .replace("&", "#amp;")
        .replace("`", "#96;")
        .replace("\\", "#92;")
        .replace("$", "#36;")
    )
    escaped = re.sub(r"(fa[bklrs]?):(?=fa-)", r"\1#58;", escaped)
    return "<br/>".join(escaped.splitlines())


def _label(entity: Node | Network) -> str:
    return f'"{_escape(entity.name or entity.id)}"'


def _physical(inventory: Inventory) -> str:
    lines = ["flowchart LR"]
    interfaces: dict[str, dict[str, Interface]] = {
        node.id: {interface.name: interface for interface in node.interfaces} for node in inventory.nodes
    }
    selected = {node.id for node in inventory.nodes if not isinstance(node, Vm)}
    for node in inventory.nodes:
        if not isinstance(node, Vm):
            lines.append(f"  {_mermaid_id('n', node.id)}[{_label(node)}]")
    for link in inventory.links:
        if link.a.node not in selected or link.b.node not in selected:
            continue
        if link.a.port is None or link.b.port is None:
            continue
        a_interface = interfaces.get(link.a.node, {}).get(link.a.port)
        b_interface = interfaces.get(link.b.node, {}).get(link.b.port)
        if a_interface is None or b_interface is None:
            continue
        if a_interface.type != "physical" or b_interface.type != "physical":
            continue
        a = _mermaid_id("n", link.a.node)
        b = _mermaid_id("n", link.b.node)
        label = f"{_escape(link.a.port)} - {_escape(link.b.port)}"
        lines.append(f'  {a} ---|"{label}"| {b}')
    for power in inventory.power:
        if power.source.node not in selected or power.target.node not in selected:
            continue
        source = _mermaid_id("n", power.source.node)
        target = _mermaid_id("n", power.target.node)
        if power.type == "poe":
            label = f"poe {power.source.port or ''}"
            lines.append(f'  {source} -.->|"{_escape(label)}"| {target}')
        elif power.source.port is not None:
            lines.append(f'  {source} -.->|"{_escape(power.source.port)}"| {target}')
        else:
            lines.append(f"  {source} -.-> {target}")
    return "\n".join(lines)


def _node_networks(node: Node, networks: Sequence[Network]) -> list[str]:
    present: set[str] = set()
    for interface in node.interfaces:
        if interface.untagged is not None:
            present.add(interface.untagged)
        present.update(interface.tagged)
    return [network.id for network in networks if network.id in present]


def _logical(inventory: Inventory) -> str:
    lines = ["flowchart LR"]
    memberships = [(node, _node_networks(node, inventory.networks)) for node in inventory.nodes]
    for network in inventory.networks:
        if not any(network.id in networks for _, networks in memberships):
            continue
        lines.append(f"  subgraph {_mermaid_id('net', network.id)}[{_label(network)}]")
        members = [node for node, networks in memberships if networks == [network.id]]
        if members:
            for node in members:
                lines.append(f"    {_mermaid_id('n', node.id)}[{_label(node)}]")
        else:
            placeholder = _mermaid_id("p", network.id)
            lines.append(f'    {placeholder}[" "]')
            lines.append(f"    style {placeholder} fill:none,stroke:none")
        lines.append("  end")
    for node, networks in memberships:
        if len(networks) > 1:
            node_id = _mermaid_id("n", node.id)
            lines.append(f"  {node_id}[{_label(node)}]")
            for network_id in networks:
                lines.append(f"  {node_id} --- {_mermaid_id('net', network_id)}")
    return "\n".join(lines)


_RENDERERS: dict[str, Callable[[Inventory], str]] = {
    "physical": _physical,
    "logical": _logical,
}


def render_diagram(inventory: Inventory, spec: DiagramSpec) -> str:
    """Render one Mermaid diagram after applying the spec's scope rules."""
    return _RENDERERS[spec.type](apply_scope(inventory, spec.scope))


def render_diagrams(inventory: Inventory, specs: Sequence[DiagramSpec]) -> dict[str, str]:
    """Render several diagrams from one inventory, in spec order."""
    return {spec.id: render_diagram(inventory, spec) for spec in specs}
