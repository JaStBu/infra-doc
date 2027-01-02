import json
from pathlib import Path

import pytest

from infra_doc.loader import InventoryError, build_inventory, load_inventory


def write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def errors(path: Path) -> str:
    with pytest.raises(InventoryError) as caught:
        load_inventory(path)
    return str(caught.value)


def test_merges_yaml_and_json_across_subdirectories(tmp_path: Path) -> None:
    write(tmp_path, "b.yaml", "nodes: [{id: sw2, kind: switch}]")
    write(tmp_path, "a/one.json", json.dumps({"$schema": "x", "nodes": [{"id": "sw1", "kind": "switch"}]}))
    write(tmp_path, "a/two.yml", "$schema: x\nnetworks: [{id: lan}]")
    write(tmp_path, "empty.yaml", "")
    write(tmp_path, "comments.yaml", "# nothing\n")
    write(tmp_path, ".hidden.yaml", "broken: [")
    write(tmp_path, ".git/x.yaml", "broken: [")
    write(tmp_path, "notes.txt", "broken: [")
    inventory = load_inventory(tmp_path)
    assert [node.id for node in inventory.nodes] == ["sw1", "sw2"]
    assert [network.id for network in inventory.networks] == ["lan"]


def test_single_file(tmp_path: Path) -> None:
    path = write(tmp_path, "a.yaml", "nodes: [{id: sw, kind: switch}]")
    assert load_inventory(str(path)).nodes[0].id == "sw"


def test_dates_stay_strings_and_merge_keys_work(tmp_path: Path) -> None:
    text = """
nodes:
  - &base {id: sw1, kind: switch, attributes: {bought: 2024-05-01}}
  - {<<: *base, id: sw2}
"""
    inventory = load_inventory(write(tmp_path, "a.yaml", text))
    assert [node.attributes["bought"] for node in inventory.nodes] == ["2024-05-01", "2024-05-01"]


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("a.yaml", "nodes: [", "invalid syntax"),
        ("a.json", "{", "invalid syntax"),
        ("a.yaml", "- a", "top level must be a mapping"),
        ("a.json", "null", "top level must be a mapping"),
        ("a.yaml", "nodes: []\nnodes: []", "duplicate key 'nodes'"),
        ("a.yaml", "nodes: [{id: a, id: b, kind: grid}]", "duplicate key 'id'"),
        ("a.json", '{"nodes": [], "nodes": []}', "duplicate key 'nodes'"),
        ("a.yaml", "nodes: [{id: a, kind: switch, model: [1]}]", "nodes.0.model"),
    ],
)
def test_file_errors(tmp_path: Path, name: str, text: str, message: str) -> None:
    write(tmp_path, name, text)
    assert message in errors(tmp_path)


def test_unreadable_missing_and_empty_paths(tmp_path: Path) -> None:
    assert "path does not exist" in errors(tmp_path / "nope")
    assert "no YAML or JSON file" in errors(tmp_path)
    (tmp_path / "a.yaml").write_bytes(b"\xff\xfe\x00")
    assert "invalid syntax" in errors(tmp_path)
    (tmp_path / "a.yaml").unlink()
    (tmp_path / "a.yaml").symlink_to(tmp_path / "gone")
    assert "unreadable" in errors(tmp_path)


def test_parse_and_schema_errors_are_collected_together(tmp_path: Path) -> None:
    write(tmp_path, "a.yaml", "nodes: [")
    write(tmp_path, "b.yaml", "nodes: [{id: x, kind: nope}]")
    message = errors(tmp_path)
    assert "a.yaml: invalid syntax" in message
    assert "b.yaml: nodes.0" in message


def test_duplicates_name_both_files(tmp_path: Path) -> None:
    text = "nodes: [{id: sw, kind: switch}]\nlinks: [{a: 'sw:1', b: 'sw:2'}]"
    write(tmp_path, "a.yaml", text)
    write(tmp_path, "b.yaml", text)
    message = errors(tmp_path)
    for name in ("a.yaml", "b.yaml"):
        assert f"{name}: nodes.0.id: duplicate id 'sw'" in message
        assert f"{name}: links.0: duplicate link" in message


def test_reference_error_names_the_faulty_file(tmp_path: Path) -> None:
    write(tmp_path, "a.yaml", "nodes: [{id: pve, kind: host}]")
    write(tmp_path, "b.yaml", "nodes: [{id: ok, kind: vm, host: pve}, {id: bad, kind: vm, host: nope}]")
    with pytest.raises(InventoryError) as caught:
        load_inventory(tmp_path)
    [issue] = caught.value.issues
    assert (issue.source, issue.location) == (str(tmp_path / "b.yaml"), ("nodes", 1, "host"))


def test_round_trip() -> None:
    inventory = build_inventory(
        [
            (
                "memory",
                {
                    "networks": [{"id": "lan", "vlan": 10, "subnets": ["fd00::/64"], "gateway": "fd00::1"}],
                    "nodes": [
                        {
                            "id": "sw",
                            "kind": "switch",
                            "attributes": {"flag": True, "count": 1, "ratio": 1.5, "text": "1"},
                            "interfaces": [{"name": 1, "addresses": ["fd00::2/64"], "untagged": "lan"}, {"name": 2}],
                        }
                    ],
                    "links": [{"a": "sw:1", "b": "sw:2"}],
                },
            )
        ]
    )
    assert build_inventory([("dump", inventory.model_dump(mode="json"))]) == inventory
