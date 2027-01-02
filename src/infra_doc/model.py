"""Storage-agnostic data model of a homelab inventory.

Rules that concern a single object live here; cross-references are checked in `validation`.
"""

import re
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Interface, IPv4Network, IPv6Address, IPv6Interface, IPv6Network
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    GetCoreSchemaHandler,
    GetJsonSchemaHandler,
    WithJsonSchema,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema

_ID = r"[a-z0-9][a-z0-9_-]*"
_ENDPOINT = rf"{_ID}(:.+)?"
_MAC = r"[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}|[0-9A-Fa-f]{4}(\.[0-9A-Fa-f]{4}){2}"

Id = Annotated[str, Field(pattern=rf"^{_ID}$")]


def _int_to_str(value: Any) -> Any:
    # bool is a subclass of int and stays rejected.
    return str(value) if type(value) is int else value


PortName = Annotated[
    str,
    Field(min_length=1),
    BeforeValidator(_int_to_str),
    WithJsonSchema({"anyOf": [{"type": "string", "minLength": 1}, {"type": "integer"}]}),
]


def _require_prefix(value: Any) -> Any:
    # Pydantic would silently turn a bare address into /32 and would accept integers.
    if isinstance(value, IPv4Interface | IPv6Interface | IPv4Network | IPv6Network):
        return value
    if isinstance(value, str) and "/" in value:
        return value
    raise ValueError("expected a string with prefix length, e.g. 192.168.10.20/24")


def _require_address(value: Any) -> Any:
    if isinstance(value, str | IPv4Address | IPv6Address) and not isinstance(value, IPv4Interface | IPv6Interface):
        return value
    raise ValueError("expected an IP address string")


_WITH_PREFIX = (BeforeValidator(_require_prefix), WithJsonSchema({"type": "string", "pattern": "/"}))

InterfaceAddress = Annotated[IPv4Interface | IPv6Interface, *_WITH_PREFIX]
Subnet = Annotated[IPv4Network | IPv6Network, *_WITH_PREFIX]
IPAddress = Annotated[IPv4Address | IPv6Address, BeforeValidator(_require_address)]


def _normalize_mac(value: str) -> str:
    if not re.fullmatch(_MAC, value):
        raise ValueError("invalid MAC address")
    digits = re.sub(r"[^0-9a-f]", "", value.lower())
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2))


def _validate_mac(value: Any) -> Any:
    return _normalize_mac(value) if isinstance(value, str) else value


MacAddress = Annotated[
    str, BeforeValidator(_validate_mac), WithJsonSchema({"type": "string", "pattern": f"^({_MAC})$"})
]


@dataclass(frozen=True)
class Endpoint:
    """`<node-id>[:<port>]`, serialized as that string."""

    node: str
    port: str | None = None

    def __str__(self) -> str:
        return self.node if self.port is None else f"{self.node}:{self.port}"

    @classmethod
    def parse(cls, value: Any) -> Self:
        if isinstance(value, cls):
            return value
        if not isinstance(value, str) or not re.fullmatch(_ENDPOINT, value):
            raise ValueError("expected an endpoint '<node-id>[:<port>]'")
        node, separator, port = value.partition(":")
        return cls(node, port if separator else None)

    @classmethod
    def __get_pydantic_core_schema__(cls, source: type[Any], handler: GetCoreSchemaHandler) -> core_schema.CoreSchema:
        return core_schema.no_info_plain_validator_function(
            cls.parse,
            serialization=core_schema.plain_serializer_function_ser_schema(str, return_schema=core_schema.str_schema()),
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls, schema: core_schema.CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        return {"type": "string", "pattern": f"^{_ENDPOINT}$"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Interface(_Model):
    """A port, LAG, bridge, VLAN subinterface or vNIC of a node."""

    name: PortName
    type: Literal["physical", "lag", "bridge", "vlan", "virtual"] = "physical"
    members: list[PortName] = Field(default_factory=list)
    parent: PortName | None = None
    untagged: Id | None = None
    tagged: list[Id] = Field(default_factory=list)
    addresses: list[InterfaceAddress] = Field(default_factory=list)
    mac: MacAddress | None = None

    @model_validator(mode="after")
    def _check_type(self) -> Self:
        if self.members and self.type not in ("lag", "bridge"):
            raise ValueError("'members' is only allowed for lag and bridge interfaces")
        if self.type == "lag" and not self.members:
            raise ValueError("a lag needs at least one member")
        if self.type == "vlan":
            if self.parent is None or self.untagged is None:
                raise ValueError("a vlan interface needs 'parent' and 'untagged'")
            if self.tagged:
                raise ValueError("'tagged' is not allowed for vlan interfaces")
        elif self.parent is not None:
            raise ValueError("'parent' is only allowed for vlan interfaces")
        return self


class _Entity(_Model):
    id: Id
    name: str | None = None
    description: str | None = None
    tags: list[str] = Field(default_factory=list)
    attributes: dict[str, str | int | float | bool] = Field(default_factory=dict)


class _Node(_Entity):
    interfaces: list[Interface] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_interfaces(self) -> Self:
        by_name: dict[str, Interface] = {}
        for interface in self.interfaces:
            if interface.name in by_name:
                raise ValueError(f"duplicate interface name '{interface.name}'")
            by_name[interface.name] = interface
        for interface in self.interfaces:
            parent = by_name.get(interface.parent) if interface.parent is not None else None
            if parent is not None and parent.type == "vlan":
                raise ValueError(f"parent of '{interface.name}' must not be a vlan interface")
        return self


class _Consumer(_Node):
    power_draw_w: float | None = Field(default=None, ge=0)


class Router(_Consumer):
    """Router, firewall or separate modem/ONT."""

    kind: Literal["router"]
    model: str | None = None
    poe_budget_w: float | None = Field(default=None, gt=0)


class Switch(_Consumer):
    """Network switch."""

    kind: Literal["switch"]
    model: str | None = None
    poe_budget_w: float | None = Field(default=None, gt=0)


class Host(_Consumer):
    """Physical machine or hypervisor."""

    kind: Literal["host"]
    model: str | None = None
    hypervisor: str | None = None


class Vm(_Node):
    """Virtual machine on a host."""

    kind: Literal["vm"]
    host: Id


class Device(_Consumer):
    """Other end device, e.g. access point, camera or printer."""

    kind: Literal["device"]
    model: str | None = None


class Isp(_Node):
    """Provider access line."""

    kind: Literal["isp"]
    provider: str | None = None
    down_mbps: float | None = Field(default=None, gt=0)
    up_mbps: float | None = Field(default=None, gt=0)


class Grid(_Node):
    """Mains connection."""

    kind: Literal["grid"]


class Ups(_Consumer):
    """Uninterruptible power supply."""

    kind: Literal["ups"]
    model: str | None = None
    capacity_va: float | None = Field(default=None, gt=0)
    max_output_w: float | None = Field(default=None, gt=0)


class PoeInjector(_Consumer):
    """PoE injector."""

    kind: Literal["poe_injector"]
    model: str | None = None
    poe_budget_w: float | None = Field(default=None, gt=0)


Node = Annotated[
    Router | Switch | Host | Vm | Device | Isp | Grid | Ups | PoeInjector,
    Field(discriminator="kind"),
]


class Network(_Entity):
    """VLAN and/or IP subnets."""

    vlan: int | None = Field(default=None, ge=1, le=4094)
    subnets: list[Subnet] = Field(default_factory=list)
    gateway: IPAddress | None = None


class Link(_Model):
    """Cable or virtual connection between two interfaces."""

    a: Endpoint
    b: Endpoint
    description: str | None = None
    medium: Literal["copper", "fiber", "dac"] | None = None
    speed_mbps: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _check_ports(self) -> Self:
        if self.a.port is None or self.b.port is None:
            raise ValueError("both ends of a link need a port")
        return self


class PowerLink(_Model):
    """Directed power connection from `source` to `target`."""

    source: Endpoint
    target: Endpoint
    type: Literal["mains", "poe"] = "mains"
    description: str | None = None

    @model_validator(mode="after")
    def _check_ports(self) -> Self:
        if self.type == "poe" and (self.source.port is None or self.target.port is None):
            raise ValueError("both ends of a poe connection need a port")
        return self


class ClusterMember(_Model):
    node: Id
    role: Literal["control_plane", "worker"]


class Cluster(_Entity):
    """Kubernetes cluster made of VMs and hosts."""

    kind: Literal["kubernetes"]
    members: list[ClusterMember] = Field(min_length=1)
    pod_cidrs: list[Subnet] = Field(default_factory=list)
    service_cidrs: list[Subnet] = Field(default_factory=list)


class Inventory(_Model):
    """A documented network: flat lists whose elements reference each other by ID."""

    schema_version: Literal[1] = 1
    networks: list[Network] = Field(default_factory=list)
    nodes: list[Node] = Field(default_factory=list)
    clusters: list[Cluster] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    power: list[PowerLink] = Field(default_factory=list)

    def upper_interfaces(self, endpoint: Endpoint | str) -> list[Interface]:
        """Interfaces of the same node directly above the given one (lag, bridge or vlan)."""
        endpoint = Endpoint.parse(endpoint)
        node = next((node for node in self.nodes if node.id == endpoint.node), None)
        if node is None or endpoint.port is None:
            return []
        return [i for i in node.interfaces if endpoint.port in i.members or i.parent == endpoint.port]


def json_schema() -> dict[str, Any]:
    """JSON Schema of one inventory file."""
    schema = Inventory.model_json_schema()
    # Editor support; the loader drops the key.
    schema["properties"] = {"$schema": {"type": "string"}, **schema["properties"]}
    return schema
