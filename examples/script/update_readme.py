"""Regenerate Mermaid diagram blocks in Markdown files."""

import argparse
import contextlib
import io
import re
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path

from infra_doc.cli import main as cli_main

_START = re.compile(r"^<!--\s+infra-doc-diagram(?:\s+(.*?))?\s*-->$")
_END = "<!-- /infra-doc-diagram -->"


class UpdateError(Exception):
    """A diagram block could not be generated."""


def _generate(markdown: Path, arguments: str, line_number: int) -> str:
    try:
        argv = ["diagram", *shlex.split(arguments)]
    except ValueError as error:
        raise UpdateError(f"{markdown}:{line_number}: invalid diagram arguments: {error}") from error
    stdout = io.StringIO()
    try:
        with contextlib.chdir(markdown.parent), contextlib.redirect_stdout(stdout):
            code = cli_main(argv)
    except SystemExit as error:
        exit_code = error.code if isinstance(error.code, int) else 1
        raise UpdateError(
            f"{markdown}:{line_number}: diagram command '{arguments}' failed with exit code {exit_code}"
        ) from error
    if code != 0:
        raise UpdateError(f"{markdown}:{line_number}: diagram command '{arguments}' failed with exit code {code}")
    code_block = stdout.getvalue().rstrip("\n")
    # --config without --id succeeds, but prints a JSON object of all diagrams.
    if not code_block.startswith("flowchart "):
        raise UpdateError(f"{markdown}:{line_number}: diagram command '{arguments}' must select one diagram (--id)")
    return code_block


def _update_file(path: Path, check: bool) -> bool:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        content = line.rstrip("\r\n")
        match = _START.fullmatch(content.strip())
        if match is None:
            output.append(line)
            index += 1
            continue
        end = index + 1
        while end < len(lines) and lines[end].strip() != _END:
            if _START.fullmatch(lines[end].strip()):
                raise UpdateError(f"{path}:{index + 1}: unclosed infra-doc-diagram block")
            end += 1
        if end >= len(lines):
            raise UpdateError(f"{path}:{index + 1}: unclosed infra-doc-diagram block")
        arguments = match.group(1) or ""
        code = _generate(path, arguments, index + 1)
        newline = "\r\n" if line.endswith("\r\n") else "\n"
        output.append(line)
        output.append(f"```mermaid{newline}")
        for code_line in code.splitlines():
            output.append(f"{code_line}{newline}")
        output.append(f"```{newline}")
        output.append(lines[end])
        index = end + 1
    updated = "".join(output)
    stale = updated != text
    if stale and not check:
        path.write_text(updated, encoding="utf-8")
    return stale


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate Mermaid diagram blocks in Markdown files.")
    parser.add_argument("--check", action="store_true", help="only report stale files, do not write")
    parser.add_argument("files", nargs="+", type=Path)
    arguments = parser.parse_args(argv)
    stale_files: list[Path] = []
    for path in arguments.files:
        try:
            if _update_file(path, arguments.check):
                stale_files.append(path)
        except UpdateError as error:
            print(error, file=sys.stderr)
            return 1
        except OSError as error:
            print(f"{path}: unreadable: {error}", file=sys.stderr)
            return 1
    if arguments.check and stale_files:
        for path in stale_files:
            print(f"{path}: stale")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
