# Simple example

The data in `data/inventory.yaml` describes a small homelab: an ISP access line,
a router, a switch, a Proxmox host with one VM, a UPS and one network (`lan`).

## Commands

```bash
uv run infra-doc diagram data --type logical
uv run infra-doc diagram data --type physical
```

## Logical diagram

<!-- infra-doc-diagram data --type logical -->
```mermaid
flowchart LR
  subgraph net_lan["lan"]
    n_router["router"]
    n_switch["switch"]
    n_pve1["pve1"]
    n_vm1["vm1"]
  end
```
<!-- /infra-doc-diagram -->

## Physical diagram

<!-- infra-doc-diagram data --type physical -->
```mermaid
flowchart LR
  n_isp["isp"]
  n_router["router"]
  n_switch["switch"]
  n_pve1["pve1"]
  n_grid["grid"]
  n_ups1["ups1"]
  n_isp ---|"line - wan"| n_router
  n_router ---|"lan1 - 1"| n_switch
  n_switch ---|"2 - eno1"| n_pve1
  n_grid -.->|"wall"| n_ups1
  n_ups1 -.->|"out1"| n_router
  n_ups1 -.->|"out2"| n_switch
  n_ups1 -.->|"out3"| n_pve1
```
<!-- /infra-doc-diagram -->

## Updating this README

From the repository root:

```bash
uv run python examples/script/update_readme.py examples/simple/README.md
```
