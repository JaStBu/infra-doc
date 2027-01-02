import json
from pathlib import Path

import pytest

from infra_doc.cli import main

ROOT = Path(__file__).parent.parent

SIMPLE_INVENTORY = """
nodes:
  - {id: sw1, kind: switch, interfaces: [{name: "1"}]}
  - {id: sw2, kind: switch, interfaces: [{name: "1"}]}
  - {id: ap1, kind: device, interfaces: [{name: eth0}]}
links:
  - {a: "sw1:1", b: "sw2:1"}
"""


def test_validate_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "a.yaml"
    file.write_text("nodes: [{id: sw, kind: switch}]", encoding="utf-8")
    assert main(["validate", str(file)]) == 0
    file.write_text("nodes: [{id: vm, kind: vm, host: nope}]", encoding="utf-8")
    assert main(["validate", str(file)]) == 1
    assert "nodes.0.host" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["validate"], ["unknown"]])
def test_usage_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(argv)
    assert caught.value.code == 2


def test_committed_schema_is_in_sync(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["schema"]) == 0
    output = capsys.readouterr().out
    assert output == (ROOT / "schema" / "inventory.schema.json").read_text(encoding="utf-8")
    assert json.loads(output)["properties"]["$schema"] == {"type": "string"}


def write_inventory(path: Path, text: str = SIMPLE_INVENTORY) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_diagram_single_to_stdout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    inventory = write_inventory(tmp_path / "inventory.yaml")
    assert main(["diagram", str(inventory), "--type", "physical"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("flowchart LR\n")
    assert 'n_sw1["sw1"]' in output
    assert 'n_sw1 ---|"1 - 1"| n_sw2' in output


def test_diagram_include_exclude_order(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    inventory = write_inventory(tmp_path / "inventory.yaml")
    assert (
        main(
            [
                "diagram",
                str(inventory),
                "--type",
                "physical",
                "--include",
                "nodes=^sw1$",
                "--exclude",
                "nodes=^sw1$",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.strip() == "flowchart LR"

    assert (
        main(
            [
                "diagram",
                str(inventory),
                "--type",
                "physical",
                "--exclude",
                "nodes=^sw1$",
                "--include",
                "nodes=^sw1$",
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert 'n_sw1["sw1"]' in output
    assert 'n_sw2["sw2"]' in output
    assert 'n_ap1["ap1"]' in output


def make_config_project(tmp_path: Path) -> tuple[Path, Path]:
    data = write_inventory(
        tmp_path / "data" / "inventory.yaml",
        """
networks:
  - {id: lan}
nodes:
  - {id: sw1, kind: switch, interfaces: [{name: "1", untagged: lan}]}
  - {id: injector1, kind: poe_injector, interfaces: [{name: in}, {name: out}]}
links:
  - {a: "sw1:1", b: "injector1:in"}
""",
    )
    config = tmp_path / "config" / "diagrams.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        json.dumps(
            {
                "data": "../data",
                "diagrams": [
                    {"id": "logical", "type": "logical"},
                    {"id": "physical", "type": "physical", "scope": [{"exclude": {"kind": "^poe"}}]},
                ],
            }
        ),
        encoding="utf-8",
    )
    return config, data


def test_diagram_config_relative_data_and_ids(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config, _ = make_config_project(tmp_path)
    assert main(["diagram", "--config", str(config)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert list(result) == ["logical", "physical"]
    assert result["logical"].startswith("flowchart LR")
    assert "subgraph net_lan" in result["logical"]
    assert "n_injector1" not in result["physical"]

    assert main(["diagram", "--config", str(config), "--id", "logical"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("flowchart LR")
    assert not output.lstrip().startswith("{")


def test_diagram_path_overrides_config_data(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config, _ = make_config_project(tmp_path)
    other = write_inventory(
        tmp_path / "other.yaml",
        "nodes:\n  - {id: other, kind: grid}\n",
    )
    assert main(["diagram", "--config", str(config), "--id", "physical", str(other)]) == 0
    output = capsys.readouterr().out
    assert 'n_other["other"]' in output
    assert "n_sw1" not in output


def test_diagram_config_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    inventory = write_inventory(tmp_path / "inventory.yaml")
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{", encoding="utf-8")
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text(
        '{"diagrams": [{"id": "a", "type": "logical"}], "diagrams": []}',
        encoding="utf-8",
    )
    schema_error = tmp_path / "schema.json"
    schema_error.write_text('{"diagrams": []}', encoding="utf-8")
    valid = tmp_path / "valid.json"
    valid.write_text(
        json.dumps(
            {
                "data": str(inventory),
                "diagrams": [{"id": "logical", "type": "logical"}],
            }
        ),
        encoding="utf-8",
    )
    invalid_inventory = tmp_path / "invalid.yaml"
    invalid_inventory.write_text("nodes: [{id: vm, kind: vm, host: nope}]", encoding="utf-8")
    overflow = tmp_path / "overflow.json"
    overflow.write_text(
        json.dumps(
            {
                "data": str(inventory),
                "diagrams": [
                    {
                        "id": "x",
                        "type": "physical",
                        "scope": [{"include": {"nodes": "a{4294967296}"}}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    cases = [
        (["diagram", "--config", str(tmp_path / "missing.json")], "unreadable"),
        (["diagram", "--config", str(bad_json)], "invalid syntax"),
        (["diagram", "--config", str(duplicate)], "duplicate key"),
        (["diagram", "--config", str(schema_error)], "diagrams"),
        (["diagram", "--config", str(valid), "--id", "nope"], "unknown diagram id"),
        (["diagram", str(invalid_inventory), "--type", "logical"], "nodes.0.host"),
        (["diagram", "--config", str(overflow)], f"{overflow}:"),
    ]
    for argv, expected in cases:
        assert main(argv) == 1
        error = capsys.readouterr().err
        assert expected in error
        assert "Traceback" not in error


@pytest.fixture
def cli_files(tmp_path: Path) -> tuple[Path, Path]:
    inventory = write_inventory(tmp_path / "inventory.yaml")
    config, _ = make_config_project(tmp_path / "project")
    return inventory, config


@pytest.mark.parametrize(
    "case",
    [
        "missing_path",
        "missing_type",
        "type_with_config",
        "include_with_config",
        "exclude_with_config",
        "malformed_rule",
        "invalid_selector",
        "invalid_regex_overflow",
        "id_without_config",
        "bad_type",
    ],
)
def test_diagram_usage_errors(case: str, cli_files: tuple[Path, Path], capsys: pytest.CaptureFixture[str]) -> None:
    inventory, config = cli_files
    arguments = {
        "missing_path": ["diagram"],
        "missing_type": ["diagram", str(inventory)],
        "type_with_config": ["diagram", "--config", str(config), "--type", "logical"],
        "include_with_config": ["diagram", "--config", str(config), "--include", "nodes=."],
        "exclude_with_config": ["diagram", "--config", str(config), "--exclude", "nodes=."],
        "malformed_rule": ["diagram", str(inventory), "--type", "logical", "--include", "nodes"],
        "invalid_selector": ["diagram", str(inventory), "--type", "logical", "--include", "kind=[bad"],
        "invalid_regex_overflow": [
            "diagram",
            str(inventory),
            "--type",
            "logical",
            "--include",
            "nodes=a{4294967296}",
        ],
        "id_without_config": ["diagram", str(inventory), "--type", "logical", "--id", "x"],
        "bad_type": ["diagram", str(inventory), "--type", "bogus"],
    }[case]
    with pytest.raises(SystemExit) as caught:
        main(arguments)
    assert caught.value.code == 2
    capsys.readouterr()
