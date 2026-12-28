"""Smoke tests for the package skeleton."""

import importlib.metadata

import infra_doc


def test_import_and_version() -> None:
    assert infra_doc.__version__ == importlib.metadata.version("infra-doc")
