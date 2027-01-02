import json
from pathlib import Path

import pytest

from infra_doc.cli import main

ROOT = Path(__file__).parent.parent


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
