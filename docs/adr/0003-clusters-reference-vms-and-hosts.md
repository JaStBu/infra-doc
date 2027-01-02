# ADR-0003: Kubernetes clusters reference VMs and hosts

- Status: Accepted
- Date: 2027-01-02

## Context

A Kubernetes node runs on a VM or bare-metal host that is already in the inventory.

## Decision

A cluster lists its members as node IDs with a role. There are no separate Kubernetes node entities.

## Alternatives considered

- A `k8s_node` kind placed on a VM or host: duplicates names, addresses and interfaces.
- A role field on nodes: cannot express the cluster and its CIDRs.

## Consequences

Each machine is described once. Data specific to a Kubernetes node would have to be added to the cluster member.
