import importlib.util
from pathlib import Path
from types import ModuleType
from typing import get_args

import pytest

from infra_doc.loader import load_inventory
from infra_doc.model import Interface, Inventory, Node

EXAMPLES = Path(__file__).parent.parent / "examples"
SCRIPT = EXAMPLES / "script" / "update_readme.py"


@pytest.fixture(scope="module")
def extended() -> Inventory:
    return load_inventory(EXAMPLES / "extended" / "data")


def load_script() -> ModuleType:
    specification = importlib.util.spec_from_file_location("update_readme", SCRIPT)
    assert specification is not None and specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def test_simple_loads() -> None:
    assert load_inventory(EXAMPLES / "simple" / "data").nodes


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


STALE_BLOCK = """# Example

<!-- infra-doc-diagram data --type physical -->
```mermaid
flowchart LR
  stale
```
<!-- /infra-doc-diagram -->
"""


def make_update_project(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    data.mkdir()
    (data / "inventory.yaml").write_text(
        "nodes:\n  - {id: sw1, kind: switch}\n",
        encoding="utf-8",
    )
    readme = tmp_path / "README.md"
    readme.write_text(STALE_BLOCK, encoding="utf-8")
    return readme


def test_update_readme_check_and_fix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    update_readme = load_script()
    readme = make_update_project(tmp_path)
    original = readme.read_text(encoding="utf-8")

    assert update_readme.main(["--check", str(readme)]) == 1
    assert readme.read_text(encoding="utf-8") == original
    output = capsys.readouterr().out
    assert str(readme) in output

    assert update_readme.main([str(readme)]) == 0
    updated = readme.read_text(encoding="utf-8")
    assert updated != original
    assert "flowchart LR" in updated
    assert 'n_sw1["sw1"]' in updated
    assert update_readme.main(["--check", str(readme)]) == 0


def test_update_readme_unclosed_block(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    update_readme = load_script()
    readme = tmp_path / "README.md"
    readme.write_text("<!-- infra-doc-diagram data --type physical -->\n", encoding="utf-8")
    assert update_readme.main([str(readme)]) != 0
    error = capsys.readouterr().err
    assert str(readme) in error
    assert ":1:" in error


def test_update_readme_nested_start_marker(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    update_readme = load_script()
    readme = tmp_path / "README.md"
    text = """<!-- infra-doc-diagram data --type physical -->
prose

<!-- infra-doc-diagram data --type physical -->
```mermaid
flowchart LR
```
<!-- /infra-doc-diagram -->
"""
    readme.write_text(text, encoding="utf-8")
    assert update_readme.main([str(readme)]) != 0
    error = capsys.readouterr().err
    assert str(readme) in error
    assert ":1:" in error
    assert readme.read_text(encoding="utf-8") == text


def test_update_readme_failing_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    update_readme = load_script()
    readme = tmp_path / "README.md"
    readme.write_text(STALE_BLOCK, encoding="utf-8")
    assert update_readme.main([str(readme)]) != 0
    error = capsys.readouterr().err
    assert str(readme) in error
    assert ":3:" in error


def test_update_readme_rejects_config_without_id(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    update_readme = load_script()
    readme = make_update_project(tmp_path)
    (tmp_path / "diagrams.json").write_text(
        '{"data": "data", "diagrams": [{"id": "p", "type": "physical"}]}', encoding="utf-8"
    )
    text = "<!-- infra-doc-diagram --config diagrams.json -->\n<!-- /infra-doc-diagram -->\n"
    readme.write_text(text, encoding="utf-8")
    assert update_readme.main([str(readme)]) == 1
    assert "--id" in capsys.readouterr().err
    assert readme.read_text(encoding="utf-8") == text
