# Extended example

The data in `data/` describes a larger homelab with VLANs, LACP and active-backup
bonds, PoE, redundant power and a Kubernetes cluster.

`diagrams.json` defines four diagrams and points `data` at the `data` folder
(relative to the config file):

- `logical`: logical networks with nodes grouped by network.
- `physical`: all cables and power connections.
- `power`: power connections only (`links` excluded by scope).
- `network`: cables only, without power and without PoE injectors.

Scope rules are evaluated in order per element type. `include`/`exclude` selectors
match regexes against IDs, kinds, names and tags; see the usage documentation for
the full syntax.

## Commands

```bash
uv run infra-doc diagram --config diagrams.json
uv run infra-doc diagram --config diagrams.json --id logical
```

## Logical

<!-- infra-doc-diagram --config diagrams.json --id logical -->
```mermaid
flowchart LR
  subgraph net_mgmt["mgmt"]
    p_mgmt[" "]
    style p_mgmt fill:none,stroke:none
  end
  subgraph net_servers["servers"]
    n_metal1["metal1"]
    n_k8s_hcp1["k8s-cp1"]
    n_dns1["dns1"]
    n_k8s_hw1["k8s-w1"]
  end
  subgraph net_iot["iot"]
    n_cam1["cam1"]
    n_automation1["automation1"]
  end
  subgraph net_clients["clients"]
    p_clients[" "]
    style p_clients fill:none,stroke:none
  end
  n_ap1["ap1"]
  n_ap1 --- net_mgmt
  n_ap1 --- net_iot
  n_ap1 --- net_clients
  n_pve1["pve1"]
  n_pve1 --- net_mgmt
  n_pve1 --- net_servers
  n_pve1 --- net_iot
  n_pve2["pve2"]
  n_pve2 --- net_mgmt
  n_pve2 --- net_servers
  n_pve2 --- net_iot
  n_fw1["fw1"]
  n_fw1 --- net_mgmt
  n_fw1 --- net_servers
  n_fw1 --- net_iot
  n_fw1 --- net_clients
  n_sw1["sw1"]
  n_sw1 --- net_mgmt
  n_sw1 --- net_servers
  n_sw1 --- net_iot
  n_sw1 --- net_clients
  n_sw2["sw2"]
  n_sw2 --- net_mgmt
  n_sw2 --- net_servers
  n_sw2 --- net_iot
```
<!-- /infra-doc-diagram -->

## Physical

<!-- infra-doc-diagram --config diagrams.json --id physical -->
```mermaid
flowchart LR
  n_injector1["injector1"]
  n_ap1["ap1"]
  n_cam1["cam1"]
  n_pve1["pve1"]
  n_pve2["pve2"]
  n_metal1["metal1"]
  n_isp["isp"]
  n_modem["modem"]
  n_fw1["fw1"]
  n_sw1["sw1"]
  n_sw2["sw2"]
  n_grid["grid"]
  n_ups1["ups1"]
  n_isp ---|"line - pon"| n_modem
  n_modem ---|"eth0 - ether1"| n_fw1
  n_fw1 ---|"ether2 - 8"| n_sw1
  n_sw1 ---|"7 - 8"| n_sw2
  n_sw1 ---|"1 - eno1"| n_pve1
  n_sw1 ---|"2 - eno2"| n_pve1
  n_sw1 ---|"3 - eno1"| n_pve2
  n_sw2 ---|"1 - eno2"| n_pve2
  n_sw2 ---|"2 - eth0"| n_metal1
  n_sw1 ---|"5 - in"| n_injector1
  n_injector1 ---|"out - eth0"| n_ap1
  n_sw2 ---|"3 - eth0"| n_cam1
  n_grid -.->|"wall1"| n_ups1
  n_ups1 -.->|"out1"| n_modem
  n_ups1 -.->|"out2"| n_fw1
  n_ups1 -.->|"out3"| n_sw1
  n_ups1 -.->|"out4"| n_sw2
  n_ups1 -.->|"out5"| n_pve1
  n_grid -.->|"wall2"| n_pve1
  n_ups1 -.->|"out6"| n_pve2
  n_grid -.->|"wall3"| n_metal1
  n_ups1 -.->|"out7"| n_injector1
  n_injector1 -.->|"poe out"| n_ap1
  n_sw2 -.->|"poe 3"| n_cam1
```
<!-- /infra-doc-diagram -->

## Power only

<!-- infra-doc-diagram --config diagrams.json --id power -->
```mermaid
flowchart LR
  n_injector1["injector1"]
  n_ap1["ap1"]
  n_cam1["cam1"]
  n_pve1["pve1"]
  n_pve2["pve2"]
  n_metal1["metal1"]
  n_isp["isp"]
  n_modem["modem"]
  n_fw1["fw1"]
  n_sw1["sw1"]
  n_sw2["sw2"]
  n_grid["grid"]
  n_ups1["ups1"]
  n_grid -.->|"wall1"| n_ups1
  n_ups1 -.->|"out1"| n_modem
  n_ups1 -.->|"out2"| n_fw1
  n_ups1 -.->|"out3"| n_sw1
  n_ups1 -.->|"out4"| n_sw2
  n_ups1 -.->|"out5"| n_pve1
  n_grid -.->|"wall2"| n_pve1
  n_ups1 -.->|"out6"| n_pve2
  n_grid -.->|"wall3"| n_metal1
  n_ups1 -.->|"out7"| n_injector1
  n_injector1 -.->|"poe out"| n_ap1
  n_sw2 -.->|"poe 3"| n_cam1
```
<!-- /infra-doc-diagram -->

## Network only

<!-- infra-doc-diagram --config diagrams.json --id network -->
```mermaid
flowchart LR
  n_ap1["ap1"]
  n_cam1["cam1"]
  n_pve1["pve1"]
  n_pve2["pve2"]
  n_metal1["metal1"]
  n_isp["isp"]
  n_modem["modem"]
  n_fw1["fw1"]
  n_sw1["sw1"]
  n_sw2["sw2"]
  n_grid["grid"]
  n_ups1["ups1"]
  n_isp ---|"line - pon"| n_modem
  n_modem ---|"eth0 - ether1"| n_fw1
  n_fw1 ---|"ether2 - 8"| n_sw1
  n_sw1 ---|"7 - 8"| n_sw2
  n_sw1 ---|"1 - eno1"| n_pve1
  n_sw1 ---|"2 - eno2"| n_pve1
  n_sw1 ---|"3 - eno1"| n_pve2
  n_sw2 ---|"1 - eno2"| n_pve2
  n_sw2 ---|"2 - eth0"| n_metal1
  n_sw2 ---|"3 - eth0"| n_cam1
```
<!-- /infra-doc-diagram -->

## Updating this README

From the repository root:

```bash
uv run python examples/script/update_readme.py examples/extended/README.md
```
