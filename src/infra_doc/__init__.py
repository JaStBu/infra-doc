"""infra-doc: document networks and generate architecture diagrams."""

from importlib.metadata import PackageNotFoundError, version

# The version comes from the installed package metadata (`version` in pyproject.toml).
# Without an installed package there is no metadata.
try:
    __version__ = version("infra-doc")
except PackageNotFoundError:
    __version__ = "unknown"
