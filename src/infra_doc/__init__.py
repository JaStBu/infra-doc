"""infra-doc: document networks and generate architecture diagrams."""

from importlib.metadata import PackageNotFoundError, version

from .loader import InventoryError, build_inventory, load_inventory
from .model import (
    Cluster,
    ClusterMember,
    Device,
    Endpoint,
    Grid,
    Host,
    Interface,
    Inventory,
    Isp,
    Link,
    Network,
    Node,
    PoeInjector,
    PowerLink,
    Router,
    Switch,
    Ups,
    Vm,
    json_schema,
)
from .validation import Issue, validate_inventory

__all__ = [
    "Cluster",
    "ClusterMember",
    "Device",
    "Endpoint",
    "Grid",
    "Host",
    "Interface",
    "Inventory",
    "InventoryError",
    "Isp",
    "Issue",
    "Link",
    "Network",
    "Node",
    "PoeInjector",
    "PowerLink",
    "Router",
    "Switch",
    "Ups",
    "Vm",
    "build_inventory",
    "json_schema",
    "load_inventory",
    "validate_inventory",
]

# The version comes from the installed package metadata (`version` in pyproject.toml).
# Without an installed package there is no metadata.
try:
    __version__ = version("infra-doc")
except PackageNotFoundError:
    __version__ = "unknown"
