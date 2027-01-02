# Data model

## Inventory

| Field | Element | Key |
|---|---|---|
| `schema_version` | literal `1` (default); changes only on incompatible format changes | |
| `networks` | Network | `id` |
| `nodes` | Node, selected by `kind` | `id` |
| `clusters` | Cluster | `id` |
| `links` | Link (data) | unordered endpoint pair |
| `power` | PowerLink (directed) | `(source, target)` |

All lists default to empty. Elements reference each other by ID only. Unknown fields are rejected.

- **ID:** `^[a-z0-9][a-z0-9_-]*$`, unique per list.
- **Endpoint:** string `"<node-id>[:<port>]"`, split at the first `:`.
- **Common fields** of nodes, networks and clusters: `id`, `name?`, `description?`, `tags`, `attributes` (string, number or boolean values; for your own data).

## Nodes

All nodes have `interfaces` (names unique per node). `router`, `switch`, `host`, `ups`, `poe_injector` and `device` consume power and have `power_draw_w?`.

| `kind` | Meaning | Extra fields (optional unless noted) |
|---|---|---|
| `router` | router, firewall, modem | `model`, `poe_budget_w` |
| `switch` | switch | `model`, `poe_budget_w` |
| `host` | physical machine, hypervisor | `model`, `hypervisor` |
| `vm` | virtual machine | `host` (**required**, ID of a `host`) |
| `device` | other end device: access point, camera, printer | `model` |
| `isp` | provider access line | `provider`, `down_mbps`, `up_mbps` |
| `grid` | mains connection | |
| `ups` | UPS | `model`, `capacity_va`, `max_output_w` |
| `poe_injector` | PoE injector | `model`, `poe_budget_w` |

Numbers are positive (`power_draw_w` may be 0). They are stored, not summed or checked.

## Interfaces

| Field | Notes |
|---|---|
| `name` | free string; integers are converted to strings, booleans and floats are rejected (also in `members`, `parent`) |
| `type` | see below, default `physical` |
| `members` | interface names; only `lag` and `bridge`, at least one for `lag` |
| `parent` | required for `vlan`, forbidden otherwise; not itself a `vlan` |
| `untagged` | network ID; required for `vlan` (the VLAN the subinterface terminates) |
| `tagged` | network IDs; forbidden for `vlan` |
| `addresses` | IPv4/IPv6 with prefix length, e.g. `192.168.10.20/24` |
| `mac` | normalized to `aa:bb:cc:dd:ee:ff` |

| `type` | Vendor terms |
|---|---|
| `physical` | port, NIC, SFP |
| `lag` | bond, link aggregation, LAG, port-channel, EtherChannel |
| `bridge` | Linux bridge, vSwitch, RouterOS bridge |
| `vlan` | VLAN subinterface (`eth0.10`), SVI on a bridge |
| `virtual` | vNIC, virtual management interface |

## Networks, links, power, clusters

- **Network:** `vlan?` (1–4094), `subnets` (CIDR with prefix length), `gateway?`.
- **Link:** `a`, `b` (both with port), `medium?` (`copper`, `fiber`, `dac`), `speed_mbps?`, `description?`.
- **PowerLink:** `source`, `target`, `type` (`mains` default, or `poe`), `description?`. For `mains` the port is a free label (outlet, PSU); for `poe` it is an interface name and required.
- **Cluster:** `kind: kubernetes`, `members` (`node`, `role`: `control_plane` or `worker`; at least one), `pod_cidrs`, `service_cidrs`.

## Validation rules

Data may be incomplete (e.g. a device without power), but what is present must be consistent.

1. All referenced IDs and interface names exist; `members` and `parent` refer to the same node; `host` of a VM is a `host`.
2. An interface is a member of at most one `lag` or `bridge`; `members` and `parent` form no cycle. `lag` members have no `untagged`, `tagged` or `addresses`. `bridge` members have no `addresses` but may have `untagged`/`tagged`.
3. A link is `physical`–`physical` (cable) or `virtual`–`bridge`. `lag` and `vlan` interfaces are never link ends.
4. `physical` and `virtual` interfaces have at most one link; `bridge` is unlimited.
5. VMs have no `physical` interfaces; a link of a VM ends on a bridge of its own host. Virtual links have no `medium`.
6. `mains` sources are `grid` or `ups`. `poe` sources are `switch`, `router` or `poe_injector` and need a link with the same two endpoints.
7. Only power consumers are powered. No power cycles. Several inputs per target are allowed.
8. VLAN numbers are unique. The network of a `vlan` interface has a `vlan` number. An address lies in a subnet of its `untagged` network, if that is set and has subnets. A gateway lies in a subnet of its network. IP addresses are unique across all interfaces.
9. Cluster members are unique per cluster and are VMs or hosts.
10. Keys are unique per list. Every occurrence of a duplicate is reported; references resolve to the first.

Not checked: addresses on interfaces without `untagged`, and VLAN consistency across both ends of a cable.

## Deriving the logical view

Cables are stored on `physical` ports only; logical adjacency is derived.

`Inventory.upper_interfaces(endpoint)` returns the interfaces of the same node directly above the given one: each `lag` or `bridge` listing it in `members` and each `vlan` with it as `parent`. The result can branch (`bond0.10`, `bond0.20`), so walk it as a tree, e.g. `eno1` → `bond0` → `bond0.10` → `vmbr10`.

- **Node networks (logical diagrams):** the networks of a node are the union of `untagged` and `tagged` over all its interfaces, limited to selected networks, in inventory order.

The following semantics are defined for future views; the library does not implement them yet.

- **Networks of a port:** going from the port up through `lag`/`bridge`, take `untagged`/`tagged` of the first interface that sets either, plus `untagged` of each `vlan` interface found on that way. Do not continue above a `vlan`.
- **LAG:** cables whose ends lead to the same pair of `lag`s form one logical link. A `lag` on one side only is valid (e.g. active-backup across two switches); each cable then stays a separate link.
- **Forwarding inside a node:**
  - `switch`, `poe_injector`: all interfaces are implicitly bridged; with explicit `bridge` interfaces only those count.
  - `poe_injector` is transparent for VLANs.
  - Other kinds: only explicit `bridge` interfaces forward.

## Modelling

- **PoE from a switch:** a link between switch port and device, plus a `power` entry of type `poe` with the same endpoints.
- **PoE injector:** node `poe_injector` with an in and an out port; cable switch → in, cable out → device; `mains` power to the injector, `poe` from out port to device. A multi-port injector has one `bridge` per in/out pair.
- **End devices:** `device` with its wired uplink. WLAN and wireless clients are not modelled.
- **VMs:** `virtual` interfaces linked to a `bridge` of the host. For a VLAN-aware bridge set the VLAN on the vNIC; otherwise use one bridge per `vlan` subinterface.
- **Kubernetes:** list VMs and hosts as cluster members; there are no separate node entities.
- **Virtual router or firewall:** `vm` with tag `router`.
- **Modem or ONT:** `router`. `isp` is the access line itself and has no power.
- **Switch management address:** a `virtual` interface.
- **Redundant PSUs:** several `power` entries with the same target node and different port labels.
- **Power strips:** not modelled; connect to `grid` or `ups` directly.
