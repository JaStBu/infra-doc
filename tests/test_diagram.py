from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from infra_doc.diagram import DiagramConfig, DiagramSpec, render_diagram, render_diagrams
from infra_doc.loader import build_inventory, load_inventory
from infra_doc.model import Inventory, Vm

EXAMPLES = Path(__file__).parent.parent / "examples"
EXTENDED_DATA = EXAMPLES / "extended" / "data"


def make_inventory(data: dict[str, Any]) -> Inventory:
    return build_inventory([("t", data)])


def render(inventory: Inventory, diagram_type: str, scope: list[dict[str, Any]] | None = None) -> str:
    spec = DiagramSpec.model_validate({"id": "d", "type": diagram_type, "scope": scope or []})
    return render_diagram(inventory, spec)


def test_physical_exact() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "grid", "kind": "grid"},
                {"id": "ups1", "kind": "ups"},
                {"id": "sw1", "kind": "switch", "interfaces": [{"name": "1"}, {"name": "2"}]},
                {
                    "id": "pve1",
                    "kind": "host",
                    "interfaces": [{"name": "eno1"}, {"name": "vmbr0", "type": "bridge"}],
                },
                {"id": "ap1", "kind": "device", "interfaces": [{"name": "eth0"}]},
                {
                    "id": "vm1",
                    "kind": "vm",
                    "host": "pve1",
                    "interfaces": [{"name": "eth0", "type": "virtual"}],
                },
            ],
            "links": [
                {"a": "sw1:1", "b": "pve1:eno1"},
                {"a": "sw1:2", "b": "ap1:eth0"},
                {"a": "vm1:eth0", "b": "pve1:vmbr0"},
            ],
            "power": [
                {"source": "grid", "target": "ups1"},
                {"source": "ups1:out1", "target": "sw1"},
                {"source": "sw1:2", "target": "ap1:eth0", "type": "poe"},
            ],
        }
    )
    assert render(inventory, "physical") == "\n".join(
        [
            "flowchart LR",
            '  n_grid["grid"]',
            '  n_ups1["ups1"]',
            '  n_sw1["sw1"]',
            '  n_pve1["pve1"]',
            '  n_ap1["ap1"]',
            '  n_sw1 ---|"1 - eno1"| n_pve1',
            '  n_sw1 ---|"2 - eth0"| n_ap1',
            "  n_grid -.-> n_ups1",
            '  n_ups1 -.->|"out1"| n_sw1',
            '  n_sw1 -.->|"poe 2"| n_ap1',
        ]
    )


def test_logical_exact() -> None:
    inventory = make_inventory(
        {
            "networks": [{"id": "lan"}, {"id": "iot"}, {"id": "unused"}],
            "nodes": [
                {"id": "sw1", "kind": "switch", "interfaces": [{"name": "1", "untagged": "lan"}]},
                {
                    "id": "router",
                    "kind": "router",
                    "interfaces": [
                        {"name": "iot", "tagged": ["iot"]},
                        {"name": "lan", "untagged": "lan"},
                    ],
                },
                {"id": "ap1", "kind": "device", "interfaces": [{"name": "eth0", "untagged": "iot"}]},
                {"id": "isp", "kind": "isp", "interfaces": [{"name": "line"}]},
            ],
        }
    )
    assert render(inventory, "logical") == "\n".join(
        [
            "flowchart LR",
            '  subgraph net_lan["lan"]',
            '    n_sw1["sw1"]',
            "  end",
            '  subgraph net_iot["iot"]',
            '    n_ap1["ap1"]',
            "  end",
            '  n_router["router"]',
            "  n_router --- net_lan",
            "  n_router --- net_iot",
        ]
    )


def test_logical_empty_networks_get_placeholder() -> None:
    inventory = make_inventory(
        {
            "networks": [{"id": "lan"}, {"id": "iot"}],
            "nodes": [
                {
                    "id": "router",
                    "kind": "router",
                    "interfaces": [
                        {"name": "lan", "untagged": "lan"},
                        {"name": "iot", "untagged": "iot"},
                    ],
                }
            ],
        }
    )
    assert render(inventory, "logical") == "\n".join(
        [
            "flowchart LR",
            '  subgraph net_lan["lan"]',
            '    p_lan[" "]',
            "    style p_lan fill:none,stroke:none",
            "  end",
            '  subgraph net_iot["iot"]',
            '    p_iot[" "]',
            "    style p_iot fill:none,stroke:none",
            "  end",
            '  n_router["router"]',
            "  n_router --- net_lan",
            "  n_router --- net_iot",
        ]
    )


def test_label_escaping_uses_mermaid_entities() -> None:
    inventory = make_inventory(
        {
            "networks": [{"id": "net", "name": "Net <#1>"}],
            "nodes": [
                {"id": "router", "kind": "router", "name": "Router <Core>"},
                {"id": "chassis", "kind": "switch", "name": "Chassis #35;"},
                {"id": "ab", "kind": "device", "name": "A & B"},
                {
                    "id": "sw1",
                    "kind": "switch",
                    "interfaces": [{"name": "eth<0>", "untagged": "net"}],
                },
                {"id": "ap1", "kind": "device", "interfaces": [{"name": "eth0"}]},
                {"id": "grid", "kind": "grid"},
            ],
            "links": [{"a": "sw1:eth<0>", "b": "ap1:eth0"}],
            "power": [{"source": "grid:wall<#1>", "target": "ap1"}],
        }
    )
    assert render(inventory, "physical") == "\n".join(
        [
            "flowchart LR",
            '  n_router["Router #lt;Core#gt;"]',
            '  n_chassis["Chassis #35;35;"]',
            '  n_ab["A #amp; B"]',
            '  n_sw1["sw1"]',
            '  n_ap1["ap1"]',
            '  n_grid["grid"]',
            '  n_sw1 ---|"eth#lt;0#gt; - eth0"| n_ap1',
            '  n_grid -.->|"wall#lt;#35;1#gt;"| n_ap1',
        ]
    )
    logical = render(inventory, "logical")
    assert 'subgraph net_net["Net #lt;#35;1#gt;"]' in logical


def test_id_encoding_and_label_escaping() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "a-b", "kind": "grid"},
                {"id": "a_b", "kind": "grid"},
                {"id": "end", "kind": "grid", "name": 'Say "hi"'},
            ]
        }
    )
    assert render(inventory, "physical") == "\n".join(
        [
            "flowchart LR",
            '  n_a_hb["a-b"]',
            '  n_a__b["a_b"]',
            '  n_end["Say #quot;hi#quot;"]',
        ]
    )


def test_network_id_encoding_and_reserved_word_node() -> None:
    inventory = make_inventory(
        {
            "networks": [{"id": "a-b"}],
            "nodes": [{"id": "end", "kind": "grid", "interfaces": [{"name": "x", "untagged": "a-b"}]}],
        }
    )
    assert render(inventory, "logical") == "\n".join(
        [
            "flowchart LR",
            '  subgraph net_a_hb["a-b"]',
            '    n_end["end"]',
            "  end",
        ]
    )


def test_render_applies_scope() -> None:
    inventory = make_inventory(
        {
            "nodes": [
                {"id": "grid", "kind": "grid"},
                {"id": "ups1", "kind": "ups"},
                {"id": "injector1", "kind": "poe_injector"},
            ],
            "power": [
                {"source": "grid:wall", "target": "ups1"},
                {"source": "ups1:out1", "target": "injector1"},
            ],
        }
    )
    code = render(inventory, "physical", [{"exclude": {"kind": "^poe"}}])
    assert "n_injector1" not in code
    assert 'n_ups1 -.->|"out1"|' not in code
    assert 'n_grid -.->|"wall"| n_ups1' in code


def test_render_diagrams_keeps_spec_order() -> None:
    inventory = make_inventory({"nodes": [{"id": "a", "kind": "grid"}]})
    specs = [
        DiagramSpec.model_validate({"id": "z", "type": "logical"}),
        DiagramSpec.model_validate({"id": "a", "type": "physical"}),
    ]
    result = render_diagrams(inventory, specs)
    assert list(result) == ["z", "a"]
    assert all(code.startswith("flowchart LR") for code in result.values())


def test_config_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError):
        DiagramConfig.model_validate(
            {
                "diagrams": [
                    {"id": "x", "type": "logical"},
                    {"id": "x", "type": "physical"},
                ]
            }
        )
    with pytest.raises(ValidationError):
        DiagramConfig.model_validate({"diagrams": []})


@pytest.fixture(scope="module")
def extended() -> Inventory:
    return load_inventory(EXTENDED_DATA)


@pytest.mark.parametrize("diagram_type", ["physical", "logical"])
def test_extended_smoke(extended: Inventory, diagram_type: str) -> None:
    code = render_diagram(extended, DiagramSpec.model_validate({"id": "d", "type": diagram_type}))
    assert code.startswith("flowchart LR")
    assert len(code.splitlines()) > 1


def test_extended_physical_has_every_non_vm_node(extended: Inventory) -> None:
    code = render_diagram(extended, DiagramSpec.model_validate({"id": "d", "type": "physical"}))
    for node in extended.nodes:
        if not isinstance(node, Vm):
            encoded = "n_" + node.id.replace("_", "__").replace("-", "_h")
            assert f"{encoded}[" in code


@pytest.mark.parametrize(
    ("name", "label"),
    [
        ("`Rack`", "#96;Rack#96;"),
        ("Rack A\nSwitch 1", "Rack A<br/>Switch 1"),
        ("Rack A\r\n<Switch>\n", "Rack A<br/>#lt;Switch#gt;"),
        ("a\\nb $$x$$", "a#92;nb #36;#36;x#36;#36;"),
        ("fa:fa-car 1:2", "fa#58;fa-car 1:2"),
    ],
)
def test_labels_render_literally(name: str, label: str) -> None:
    inventory = make_inventory({"nodes": [{"id": "a", "kind": "switch", "name": name}]})
    assert render(inventory, "physical") == f'flowchart LR\n  n_a["{label}"]'
